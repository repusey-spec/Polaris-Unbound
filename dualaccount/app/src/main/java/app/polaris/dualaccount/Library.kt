package app.polaris.dualaccount

import com.dd3boh.outertune.utils.QuickPicksShelf
import com.zionhuang.innertube.PolarisDualLibrary
import com.zionhuang.innertube.models.SongItem
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.withTimeout

data class Track(val id:String,val title:String,val artist:String,val thumbnail:String?=null)
data class Playlist(val id:String,val title:String,val count:String,val thumbnail:String?=null)
data class Page<T>(val items:List<T>,val complete:Boolean)
data class Stage<T>(val value:T?=null,val error:String?=null)
data class LibraryResult(val name:String,val playlists:Stage<Page<Playlist>>,val likes:Stage<Page<Track>>,val picks:Stage<Pair<Page<Track>,String>>)
fun mix(a:List<Track>,b:List<Track>):List<Track> {
    val seen=HashSet<String>()
    return buildList {
        for(i in 0 until maxOf(a.size,b.size)){
            a.getOrNull(i)?.let{if(seen.add(it.id))add(it)}
            b.getOrNull(i)?.let{if(seen.add(it.id))add(it)}
        }
    }
}
private fun SongItem.track()=Track(id,title,artists.joinToString(", "){it.name},thumbnail)
fun failureCode(e:Exception):String {
    if(e is TimeoutCancellationException)return "Timeout"
    return e.javaClass.simpleName.take(80)
}
suspend fun <T> stage(label:String,log:(String)->Unit,block:suspend ()->T):Stage<T> {
    log("$label begin")
    return try{
        Stage(block().also{log("$label success")})
    }catch(e:TimeoutCancellationException){
        log("$label failed Timeout");Stage(error="Timeout")
    }catch(e:CancellationException){throw e}
    catch(e:Exception){val code=failureCode(e);log("$label failed $code");Stage(error=code)}
}
class Library(private val account:Account,private val log:(String)->Unit={}):AutoCloseable {
    private val client=PolarisDualLibrary(account.cookie,account.visitor,account.dataId)
    suspend fun validate():String {
        val info=withTimeout(20000){client.accountInfo().getOrThrow()}
        val live=Account("",null,null,info.name,info.email,info.channelHandle)
        log("identity emailPresent="+(!live.email.isNullOrBlank())+" handlePresent="+(!live.handle.isNullOrBlank())+" match="+(live.identity()==account.identity()))
        check(live.hasIdentity() && live.identity()==account.identity()){"identity mismatch"}
        return live.name
    }
    private suspend fun <T> browse(id:String,playlists:Boolean,tag:String,map:(com.zionhuang.innertube.DualBrowseRow)->T):Page<T>{
        val first=withTimeout(20000){client.dualBrowse(id,null,playlists)}
        log("$tag page=1 rows="+first.rows.size+" seen="+first.seen+" dropped="+first.dropped+" next="+first.next.size+" shape="+first.recognized)
        check(first.recognized){"unrecognized browse layout"}
        val items=linkedMapOf<String,T>()
        first.rows.forEach{items.putIfAbsent(it.id,map(it))}
        val pending=ArrayDeque(first.next)
        val seen=HashSet<String>()
        var complete=true
        var page=1
        while(pending.isNotEmpty() && seen.size<40){
            val token=pending.removeFirst()
            if(!seen.add(token)){complete=false;continue}
            val result=stage("$tag continuation "+(page+1),log){
                withTimeout(20000){client.dualBrowse(null,token,playlists)}
            }
            val part=result.value
            if(part==null){complete=false;continue}
            page++
            log("$tag page=$page rows="+part.rows.size+" seen="+part.seen+" dropped="+part.dropped+" next="+part.next.size+" shape="+part.recognized)
            if(!part.recognized){complete=false;continue}
            part.rows.forEach{items.putIfAbsent(it.id,map(it))}
            part.next.forEach{if(it in seen){complete=false}else if(it !in pending)pending.add(it)}
        }
        if(pending.isNotEmpty())complete=false
        log("$tag total="+items.size+" pages=$page complete=$complete")
        return Page(items.values.toList(),complete)
    }
    suspend fun playlists():Page<Playlist> =
        browse("FEmusic_liked_playlists",true,"playlists"){Playlist(it.id,it.title,it.detail,it.thumbnail)}
    suspend fun coverCandidates703(id:String):List<String> {
        val first=client.playlist(id.removePrefix("VL")).getOrThrow()
        val song=first.songs.firstOrNull()
        return listOfNotNull(first.playlist.thumbnail,song?.thumbnail,
            song?.id?.takeIf{it.matches(Regex("[A-Za-z0-9_-]{11}"))}?.let{"https://i.ytimg.com/vi/"+it+"/hqdefault.jpg"}).distinct()
    }
    suspend fun songs(id:String,onPage:suspend (Page<Track>)->Unit={}):Page<Track> {
        if(id=="LM")return browse("VLLM",false,"likes"){Track(it.id,it.title,it.detail,it.thumbnail)}.also{onPage(it)}
        val first=withTimeout(12000){client.playlist(id.removePrefix("VL")).getOrThrow()}
        val tracks=linkedMapOf<String,Track>()
        first.songs.forEach{tracks.putIfAbsent(it.id,it.track())}
        var next=first.songsContinuation
        // Only the playlist shelf's own continuation, never the section/recommendation token.
        val seen=HashSet<String>()
        var complete=next==null&&tracks.isNotEmpty()
        onPage(Page(tracks.values.toList(),complete))
        log("playlist primary first="+tracks.size+" next="+(next!=null))
        while(next!=null&&seen.size<40&&seen.add(next)){
            val token=next
            val page=stage("playlist primary page "+(seen.size+1),log){withTimeout(8000){client.playlistContinuation(token).getOrThrow()}}.value?:break
            if(page.songs.isEmpty()&&page.continuation!=null)break
            val before=tracks.size
            page.songs.forEach{tracks.putIfAbsent(it.id,it.track())}
            next=page.continuation
            complete=next==null
            onPage(Page(tracks.values.toList(),complete))
            if(tracks.size==before&&next!=null)break
        }
        log("playlist primary total="+tracks.size+" complete="+complete+" pages="+(seen.size+1))
        return Page(tracks.values.toList(),complete)
    }
    suspend fun picks():Pair<Page<Track>,String> {
        var home=withTimeout(20000){client.home().getOrThrow()}
        var n=0
        var complete=true
        val seen=HashSet<String>()
        log("picks page=1 sections="+home.sections.size+" next="+(home.continuation!=null))
        while(home.continuation!=null && n<3 && seen.add(home.continuation!!)){
            val next=home.continuation
            val r=stage("picks continuation "+(n+2),log){withTimeout(20000){client.home(next).getOrThrow()}}
            val p=r.value
            if(p==null){complete=false;break}
            home=home.copy(sections=home.sections+p.sections,continuation=p.continuation)
            n++
            log("picks page="+(n+1)+" sections="+p.sections.size+" next="+(p.continuation!=null))
        }
        val lift=QuickPicksShelf.choose(home,"빠른 선곡") ?: QuickPicksShelf.choose(home,"Quick picks")
        val chosen=lift?.section
        val shelves=listOfNotNull(chosen)+home.sections.filter{it!==chosen&&QuickPicksShelf.lendsSongs(it)}
        val tracks=shelves.flatMap{it.items.filterIsInstance<SongItem>()}
            .filter{(it.duration?:0)<=QuickPicksShelf.SONG_MAX_SEC}.distinctBy{it.id}.take(30).map{it.track()}
        log("picks total="+tracks.size+" pages="+(n+1)+" target=30")
        return Page(tracks,complete&&(tracks.size>=30||home.continuation==null)) to (chosen?.title?:"추천 선반 없음")
    }
    suspend fun writeLike(id:String,like:Boolean):Boolean = client.writeLike702(id,like)
    override fun close()=client.close()
}
