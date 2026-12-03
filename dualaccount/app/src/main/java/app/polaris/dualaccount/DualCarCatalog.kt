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
import com.zionhuang.innertube.YouTube
import com.zionhuang.innertube.models.SongItem
import com.zionhuang.innertube.models.PlaylistItem
import com.zionhuang.innertube.models.AlbumItem
import com.zionhuang.innertube.models.BrowseEndpoint

@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
object DualCarCatalog {
    private data class Cached<T>(val at:Long,val value:T)
    private val locks=Slot.entries.associateWith{Mutex()}
    private val lists=java.util.concurrent.ConcurrentHashMap<String,Cached<Page<Playlist>>>()
    private val picks=java.util.concurrent.ConcurrentHashMap<String,Cached<Page<Track>>>()
    private val songs=java.util.concurrent.ConcurrentHashMap<String,Cached<Page<Track>>>()
    private fun key(s:Slot,a:Account)=s.name+"|"+a.identity()+"|"+a.dataId.orEmpty()
    private fun <T> fresh(c:Cached<T>?)=c?.takeIf{System.currentTimeMillis()-it.at in 0..120000}?.value
    private fun <T> store(m:java.util.concurrent.ConcurrentHashMap<String,Cached<T>>,k:String,v:T){m[k]=Cached(System.currentTimeMillis(),v);if(m.size>80)m.keys.firstOrNull{it!=k}?.let{m.remove(it)}}
    private fun slot(s:String)=Slot.entries.firstOrNull{it.name==s}
    fun hasAccounts(ctx:Context)=Slot.entries.any{AccountStore.read(ctx,it)!=null}
    private fun style(grid:Boolean,group:String?=null)=Bundle().apply{
        putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_SINGLE_ITEM,if(grid)MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_GRID_ITEM else MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)
        putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_BROWSABLE,MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_GRID_ITEM)
        putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_PLAYABLE,MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)
        group?.let{putString(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_GROUP_TITLE,it)}
    }
    private fun folder(ctx:Context,id:String,title:String,subtitle:String?=null,url:String?=null,mark:String?=null,group:String?=null)=MediaItem.Builder().setMediaId(id)
        .setMediaMetadata(MediaMetadata.Builder().setTitle(title).setSubtitle(subtitle)
            .setArtworkUri(DualArt702.uri(ctx,url,mark=mark))
            .setIsBrowsable(true).setIsPlayable(false).setMediaType(MediaMetadata.MEDIA_TYPE_FOLDER_PLAYLISTS)
            .setExtras(style(true,group)).build()).build()
    private fun song(ctx:Context,parent:String,t:Track,source:String?=null,group:String?=null)=MediaItem.Builder().setMediaId(parent+"/"+t.id)
        .setMediaMetadata(MediaMetadata.Builder().setTitle(t.title)
            .setArtworkUri(DualArt702.uri(ctx,DualArt702.songUrl(t),source))
            .setArtist(t.artist).setSubtitle(t.artist).setIsBrowsable(false).setIsPlayable(true)
            .setExtras(style(false,group)).setMediaType(MediaMetadata.MEDIA_TYPE_MUSIC).build()).build()
    private suspend fun <T> query(ctx:Context,s:Slot,a:Account,block:suspend (Library)->T):T?=try{
        withContext(Dispatchers.IO){withTimeout(18000){Library(a).use{it.validate();block(it)}}}
            .takeIf{AccountStore.read(ctx,s)?.let{key(s,it)}==key(s,a)}
    }catch(e:TimeoutCancellationException){null}catch(e:CancellationException){throw e}catch(e:Exception){null}
    private suspend fun playlistList(ctx:Context,s:Slot):List<Playlist>{
        val a=AccountStore.read(ctx,s)?:return emptyList();val k=key(s,a)
        return locks.getValue(s).withLock{
            (fresh(lists[k])?:query(ctx,s,a){it.playlists()}?.also{store(lists,k,it)}?:lists[k]?.value)?.items.orEmpty()
        }
    }
    private suspend fun recommended(ctx:Context,s:Slot):List<Track>{
        val a=AccountStore.read(ctx,s)?:return emptyList();val k=key(s,a)
        return locks.getValue(s).withLock{
            (fresh(picks[k])?:query(ctx,s,a){it.picks().first}?.also{store(picks,k,it)}?:picks[k]?.value)?.items.orEmpty()
        }
    }
    private suspend fun playlist(ctx:Context,s:Slot,id:String):List<Track>{
        val a=AccountStore.read(ctx,s)?:return emptyList();val k=key(s,a)+"|"+id
        return locks.getValue(s).withLock{
            (fresh(songs[k])?:query(ctx,s,a){it.songs(id){page->store(songs,k,page)}}?.also{store(songs,k,it)}?:songs[k]?.value)?.items.orEmpty()
        }
    }
    fun invalidateLikes(ctx:Context,s:Slot){AccountStore.read(ctx,s)?.let{songs.remove(key(s,it)+"|LM")}}
    private suspend fun mixed(ctx:Context):Pair<List<Track>,List<Track>> = coroutineScope{
        val a=async{recommended(ctx,Slot.REPUSY)};val b=async{recommended(ctx,Slot.PARAN)};a.await() to b.await()
    }
    private fun displaySource(ctx:Context)=ctx.getSharedPreferences("dual_display",Context.MODE_PRIVATE).getBoolean("source",false)
    fun menu(ctx:Context):List<MediaItem> = Slot.entries.map{
        folder(ctx,"dual7/"+it.name,it.label+" playlist",mark=if(it==Slot.REPUSY)"R" else "P")
    }+folder(ctx,"dual7/moods","Moods & Genres",mark="Moods")
    suspend fun landing(ctx:Context)=menu(ctx)+children(ctx,"dual7/mixed")
    private val moodLock=Mutex()
    private data class Category(val endpoint:BrowseEndpoint,val title:String,val group:String)
    private val categories=java.util.concurrent.ConcurrentHashMap<String,Category>()
    private val moodSongs=java.util.concurrent.ConcurrentHashMap<String,List<Track>>()
    private val publicLists=java.util.concurrent.ConcurrentHashMap<String,String>()
    private fun safeKey(s:String)=java.security.MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString(""){"%02x".format(it.toInt() and 255)}
    private suspend fun <T> publicQuery(block:suspend ()->T):T?=try{withContext(Dispatchers.IO){withTimeout(12000){block()}}}catch(e:TimeoutCancellationException){null}catch(e:CancellationException){throw e}catch(e:Exception){null}
    private fun SongItem.track()=Track(id,title,artists.joinToString(", "){it.name},thumbnail)
    private suspend fun moods(ctx:Context):List<MediaItem> = moodLock.withLock {
        val sections=publicQuery{YouTube.moodAndGenres().getOrThrow()}?:return@withLock emptyList()
        sections.flatMap{section->section.items.map{m->
            val k=safeKey(m.endpoint.browseId.orEmpty()+"|"+m.endpoint.params.orEmpty())
            categories[k]=Category(m.endpoint,m.title,section.title)
            folder(ctx,"dual7/mood/"+k,m.title,mark="Moods",group=section.title)
        }}
    }
    private suspend fun moodChildren(ctx:Context,k:String):List<MediaItem> {
        if(categories[k]==null)moods(ctx)
        val c=categories[k]?:return emptyList()
        val id=c.endpoint.browseId?:return emptyList()
        val result=publicQuery{YouTube.browse(id,c.endpoint.params).getOrThrow()}?:return emptyList()
        val parent="dual7/mood/"+k
        val tracks=result.items.flatMap{it.items.filterIsInstance<SongItem>()}.distinctBy{it.id}.map{it.track()}
        moodSongs[parent]=tracks
        return result.items.flatMap{section->section.items.mapNotNull{item->
            when(item){
                is SongItem->song(ctx,parent,item.track(),group=section.title)
                is PlaylistItem->{
                    val pk=safeKey(item.id);publicLists[pk]=item.id
                    folder(ctx,"dual7/public/"+pk,item.title,item.songCountText,item.thumbnail,group=section.title)
                }
                is AlbumItem->{
                    val pk=safeKey(item.playlistId);publicLists[pk]=item.playlistId
                    folder(ctx,"dual7/public/"+pk,item.title,item.artists?.joinToString(", "){it.name},item.thumbnail,group=section.title)
                }
                else->null
            }
        }}
    }
    private suspend fun publicChildren(ctx:Context,k:String):List<MediaItem>{
        val id=publicLists[k]?:return emptyList();val parent="dual7/public/"+k
        val first=publicQuery{YouTube.playlist(id.removePrefix("VL")).getOrThrow()}?:return emptyList()
        val items=linkedMapOf<String,Track>();first.songs.forEach{items[it.id]=it.track()}
        var next=first.songsContinuation;val seen=HashSet<String>()
        while(next!=null&&seen.size<10&&seen.add(next)){
            val token=next
            val page=publicQuery{YouTube.playlistContinuation(token).getOrThrow()}?:break
            page.songs.forEach{items.putIfAbsent(it.id,it.track())};next=page.continuation
        }
        val tracks=items.values.toList();moodSongs[parent]=tracks
        return tracks.map{song(ctx,parent,it)}
    }
    suspend fun children(ctx:Context,parent:String):List<MediaItem>{
        if(android.os.Build.VERSION.SDK_INT<28)return emptyList()
        val parts=parent.split("/")
        if(parts.size==2&&parts[1]=="mixed"){
            val(a,b)=mixed(ctx);val ai=a.map{it.id}.toSet();val bi=b.map{it.id}.toSet()
            return mix(a,b).map{t->song(ctx,parent,t,if(!displaySource(ctx))null else if(t.id in ai&&t.id in bi)"RP" else if(t.id in ai)"R" else "P","Recommendations")}
        }
        if(parent=="dual7/moods")return moods(ctx)
        if(parts.size==3&&parts[1]=="mood")return moodChildren(ctx,parts[2])
        if(parts.size==3&&parts[1]=="public")return publicChildren(ctx,parts[2])
        val s=slot(parts.getOrNull(1).orEmpty())?:return emptyList()
        if(parts.size==2)return playlistList(ctx,s).map{p->
            val item=folder(ctx,parent+"/"+p.id,p.title,p.count,p.thumbnail)
            item.buildUpon().setMediaMetadata(item.mediaMetadata.buildUpon()
                .setArtworkUri(DualArt702.playlistUri(ctx,s,p)).build()).build()
        }
        if(parts.size==3&&parts[2].matches(Regex("[A-Za-z0-9_-]{1,200}"))){
            if(playlistList(ctx,s).none{it.id==parts[2]})return emptyList()
            val badge=if(!displaySource(ctx))null else if(s==Slot.REPUSY)"R" else "P"
            return playlist(ctx,s,parts[2]).map{song(ctx,parent,it,badge)}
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
        else if(parts.size==4&&parts[1] in setOf("mood","public")){
            val parent=id.substringBeforeLast("/")
            moodSongs[parent]?:run{children(ctx,parent);moodSongs[parent].orEmpty()}
        }else if(parts.size==4){
            val s=slot(parts[1])?:return null
            if(playlistList(ctx,s).none{it.id==parts[2]})return null
            playlist(ctx,s,parts[2])
        }else return null
        val i=tracks.indexOfFirst{it.id==parts.last()};if(i<0)return null
        return tracks.map{NativeMetadata(id=it.id,title=it.title,artists=listOf(NativeMetadata.Artist(null,it.artist)),duration=-1,genre=null,thumbnailUrl=DualArt702.songUrl(it))} to i
    }
}
