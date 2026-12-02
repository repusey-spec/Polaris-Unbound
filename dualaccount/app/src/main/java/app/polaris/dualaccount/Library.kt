package app.polaris.dualaccount

import com.dd3boh.outertune.utils.QuickPicksShelf
import com.zionhuang.innertube.PolarisDualLibrary
import com.zionhuang.innertube.models.SongItem
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.withTimeout

data class Track(val id:String,val title:String,val artist:String)
data class Playlist(val id:String,val title:String,val count:String)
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
private fun SongItem.track()=Track(id,title,artists.joinToString(", "){it.name})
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
        log("identity dataIdPresent="+(!account.dataId.isNullOrBlank())+" visitorPresent="+(!account.visitor.isNullOrBlank()))
        log("identity emailPresent="+(!live.email.isNullOrBlank())+" handlePresent="+(!live.handle.isNullOrBlank())+" match="+(live.identity()==account.identity()))
        check(live.hasIdentity() && live.identity()==account.identity()){"identity mismatch"}
        return live.name
    }
    private suspend fun <T> browse(id:String?,playlists:Boolean,tag:String,initialToken:String?=null,map:(com.zionhuang.innertube.DualBrowseRow)->T):Page<T>{
        val first=withTimeout(20000){client.dualBrowse(id,initialToken,playlists)}
        first.diagnostics.forEach{log("$tag "+it)}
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
            part.diagnostics.forEach{log("$tag "+it)}
            if(!part.recognized){complete=false;continue}
            part.rows.forEach{items.putIfAbsent(it.id,map(it))}
            part.next.forEach{if(it in seen){complete=false}else if(it !in pending)pending.add(it)}
        }
        if(pending.isNotEmpty())complete=false
        log("$tag total="+items.size+" pages=$page complete=$complete")
        return Page(items.values.toList(),complete)
    }
    suspend fun playlists():Page<Playlist> {
        val found=linkedMapOf<String,Playlist>()
        var complete=false
        // Each route uses the same verified account client; do not change cookies,
        // dataSyncId, or guess account indices. Sort tokens are pinned InterTune constants.
        val routes=listOf(
            Triple("FEmusic_liked_playlists",null,"playlists default"),
            Triple(null,"4qmFsgIrEhdGRW11c2ljX2xpa2VkX3BsYXlsaXN0cxoQZ2dNR0tnUUlBUkFBb0FZQg%3D%3D","playlists alphabetical"),
            Triple(null,"4qmFsgIrEhdGRW11c2ljX2xpa2VkX3BsYXlsaXN0cxoQZ2dNR0tnUUlBQkFCb0FZQg%3D%3D","playlists recent")
        )
        for((id,token,tag) in routes){
            val result=stage(tag,log){
                browse(id,true,tag,token){Playlist(it.id,it.title,it.detail)}
            }.value ?: continue
            result.items.forEach{found.putIfAbsent(it.id,it)}
            complete=complete||result.complete
        }
        check(complete||found.isNotEmpty()){"all playlist routes failed"}
        log("playlists merged="+found.size+" completeRoute="+complete)
        return Page(found.values.toList(),complete)
    }
    suspend fun songs(id:String):Page<Track> =
        browse("VL"+id.removePrefix("VL"),false,if(id=="LM")"likes" else "playlist tracks"){Track(it.id,it.title,it.detail)}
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
    override fun close()=client.close()
}
