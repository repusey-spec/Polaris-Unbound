package app.polaris.dualaccount

import android.content.Context
import android.os.Bundle
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.session.MediaConstants
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import com.dd3boh.outertune.models.MediaMetadata as NativeMetadata

/** Only read-only isolated sessions; cache entries are bound to the live slot identity. */
@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
object DualCarCatalog {
    private data class Cached<T>(val at:Long,val value:T)
    private val mutex=Mutex()
    private val lists=linkedMapOf<String,Cached<Page<Playlist>>>()
    private val picks=linkedMapOf<String,Cached<Page<Track>>>()
    private val songs=linkedMapOf<String,Cached<Page<Track>>>()
    private fun key(s:Slot,a:Account)=s.name+"|"+a.identity()+"|"+a.dataId.orEmpty()
    private fun <T> fresh(c:Cached<T>?)=c?.takeIf{System.currentTimeMillis()-it.at in 0..60000}?.value
    private fun <T> store(m:MutableMap<String,Cached<T>>,key:String,v:T){
        m[key]=Cached(System.currentTimeMillis(),v)
        while(m.size>32)m.remove(m.keys.first())
    }
    private fun slot(s:String)=Slot.entries.firstOrNull{it.name==s}
    fun hasAccounts(ctx:Context)=Slot.entries.any{AccountStore.read(ctx,it)!=null}
    private fun folder(id:String,title:String,subtitle:String?=null)=MediaItem.Builder().setMediaId(id)
        .setMediaMetadata(MediaMetadata.Builder().setTitle(title).setSubtitle(subtitle)
            .setIsBrowsable(true).setIsPlayable(false).setMediaType(MediaMetadata.MEDIA_TYPE_FOLDER_PLAYLISTS)
            .setExtras(Bundle().apply{putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_BROWSABLE,MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_GRID_ITEM);putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_PLAYABLE,MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)}).build()).build()
    private fun song(parent:String,t:Track,source:String?=null)=MediaItem.Builder().setMediaId(parent+"/"+t.id)
        .setMediaMetadata(MediaMetadata.Builder().setTitle(if(source==null)t.title else "〔"+source+"〕 "+t.title)
            .setArtist(t.artist).setSubtitle(t.artist).setIsBrowsable(false).setIsPlayable(true)
            .setMediaType(MediaMetadata.MEDIA_TYPE_MUSIC).build()).build()
    private suspend fun <T> query(ctx:Context,s:Slot,a:Account,block:suspend (Library)->T):T? = try{
        withContext(Dispatchers.IO){withTimeout(18000){Library(a).use{it.validate();it.let{lib->block(lib)}}}}
            .takeIf{AccountStore.read(ctx,s)?.let{key(s,it)}==key(s,a)}
    }catch(e:TimeoutCancellationException){null}catch(e:CancellationException){throw e}catch(e:Exception){null}
    private suspend fun playlistList(ctx:Context,s:Slot):List<Playlist>{
        val a=AccountStore.read(ctx,s)?:return emptyList()
        val k=key(s,a)
        return mutex.withLock{
            val p=fresh(lists[k])?:query(ctx,s,a){it.playlists()}?.also{store(lists,k,it)}?:lists[k]?.value
            p?.items.orEmpty()
        }
    }
    private suspend fun recommended(ctx:Context,s:Slot):List<Track>{
        val a=AccountStore.read(ctx,s)?:return emptyList()
        val k=key(s,a)
        return mutex.withLock{
            val p=fresh(picks[k])?:query(ctx,s,a){it.picks().first}?.also{store(picks,k,it)}?:picks[k]?.value
            p?.items.orEmpty()
        }
    }
    private suspend fun playlist(ctx:Context,s:Slot,id:String):List<Track>{
        val a=AccountStore.read(ctx,s)?:return emptyList()
        val k=key(s,a)+"|"+id
        return mutex.withLock{
            val p=fresh(songs[k])?:query(ctx,s,a){it.songs(id)}?.also{store(songs,k,it)}?:songs[k]?.value
            p?.items.orEmpty()
        }
    }
    private suspend fun mixed(ctx:Context):Pair<List<Track>,List<Track>> = coroutineScope{
        val a=async{recommended(ctx,Slot.REPUSY)}
        val b=async{recommended(ctx,Slot.PARAN)}
        a.await() to b.await()
    }
    private fun displaySource(ctx:Context)=ctx.getSharedPreferences("dual_display",Context.MODE_PRIVATE).getBoolean("source",false)
    fun menu(ctx:Context):List<MediaItem> = Slot.entries.filter{AccountStore.read(ctx,it)!=null}.map{
        folder("dual7/"+it.name,it.label+" 플리")
    }+folder("dual7/mixed","추천곡")
    suspend fun children(ctx:Context,parent:String):List<MediaItem>{
        if(android.os.Build.VERSION.SDK_INT<28)return emptyList()
        val parts=parent.split("/")
        if(parts.size==2&&parts[1]=="mixed"){
            val(a,b)=mixed(ctx);val ai=a.map{it.id}.toSet();val bi=b.map{it.id}.toSet()
            return mix(a,b).map{t->song(parent,t,if(!displaySource(ctx))null else if(t.id in ai&&t.id in bi)"RP" else if(t.id in ai)"R" else "P")}
        }
        val s=slot(parts.getOrNull(1).orEmpty())?:return emptyList()
        if(parts.size==2)return playlistList(ctx,s).map{folder(parent+"/"+it.id,it.title,it.count)}
        if(parts.size==3&&parts[2].matches(Regex("[A-Za-z0-9_-]{1,200}"))){
            if(playlistList(ctx,s).none{it.id==parts[2]})return emptyList()
            return playlist(ctx,s,parts[2]).map{song(parent,it)}
        }
        return emptyList()
    }
    suspend fun item(ctx:Context,id:String):MediaItem?{
        menu(ctx).firstOrNull{it.mediaId==id}?.let{return it}
        return children(ctx,id.substringBeforeLast("/")).firstOrNull{it.mediaId==id}
    }
    suspend fun queue(ctx:Context,id:String):Pair<List<NativeMetadata>,Int>?{
        val parts=id.split("/")
        val tracks=if(parts.size==3&&parts[1]=="mixed"){val(a,b)=mixed(ctx);mix(a,b)}
        else if(parts.size==4){
            val s=slot(parts[1])?:return null
            if(playlistList(ctx,s).none{it.id==parts[2]})return null
            playlist(ctx,s,parts[2])
        }else return null
        val i=tracks.indexOfFirst{it.id==parts.last()}
        if(i<0)return null
        return tracks.map{NativeMetadata(id=it.id,title=it.title,artists=listOf(NativeMetadata.Artist(null,it.artist)),duration=-1,genre=null,thumbnailUrl="https://i.ytimg.com/vi/"+it.id+"/hqdefault.jpg")} to i
    }
}
