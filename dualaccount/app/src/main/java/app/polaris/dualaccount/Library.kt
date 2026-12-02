package app.polaris.dualaccount

import com.dd3boh.outertune.utils.QuickPicksShelf
import com.zionhuang.innertube.PolarisDualLibrary
import com.zionhuang.innertube.models.PlaylistItem
import com.zionhuang.innertube.models.SongItem
import kotlinx.coroutines.withTimeout

data class Track(val id:String,val title:String,val artist:String)
data class Playlist(val id:String,val title:String,val count:String)
data class Page<T>(val items:List<T>,val complete:Boolean)
data class LibraryResult(val name:String,val playlists:Page<Playlist>,val likes:Page<Track>,val picks:Page<Track>,val section:String)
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
class Library(private val account:Account):AutoCloseable {
    private val client=PolarisDualLibrary(account.cookie,account.visitor,account.dataId)
    suspend fun validate():String {
        val info=withTimeout(15000){client.accountInfo().getOrThrow()}
        val live=Account("",null,null,info.name,info.email,info.channelHandle)
        check(live.hasIdentity() && live.identity()==account.identity()){"identity mismatch"}
        return live.name
    }
    suspend fun playlists():Page<Playlist> {
        val first=withTimeout(15000){client.library("FEmusic_liked_playlists").getOrThrow()}
        val items=first.items.filterIsInstance<PlaylistItem>().toMutableList()
        var next=first.continuation
        val seen=HashSet<String>()
        while(next!=null && seen.size<40 && seen.add(next)){
            val token=next
            val p=withTimeout(15000){client.libraryContinuation(token).getOrThrow()}
            items.addAll(p.items.filterIsInstance<PlaylistItem>())
            next=p.continuation
        }
        return Page(items.distinctBy{it.id}.map{Playlist(it.id,it.title,it.songCountText.orEmpty())},next==null)
    }
    suspend fun songs(id:String):Page<Track> {
        val first=withTimeout(15000){client.playlist(id).getOrThrow()}
        check(first.playlist.title.isNotBlank()){"playlist not verified"}
        val items=first.songs.toMutableList()
        var next=first.songsContinuation ?: first.continuation
        val seen=HashSet<String>()
        while(next!=null && seen.size<40 && seen.add(next)){
            val token=next
            val p=withTimeout(15000){client.playlistContinuation(token).getOrThrow()}
            items.addAll(p.songs);next=p.continuation
        }
        return Page(items.distinctBy{it.id}.map{it.track()},next==null)
    }
    suspend fun picks():Pair<Page<Track>,String> {
        var home=withTimeout(15000){client.home().getOrThrow()}
        var n=0
        val seen=HashSet<String>()
        while(home.continuation!=null && n<3 && seen.add(home.continuation!!)){
            val p=withTimeout(15000){client.home(home.continuation).getOrThrow()}
            home=home.copy(sections=home.sections+p.sections,continuation=p.continuation)
            n++
        }
        val lift=QuickPicksShelf.choose(home,"빠른 선곡") ?: QuickPicksShelf.choose(home,"Quick picks")
        val chosen=lift?.section
        val shelves=listOfNotNull(chosen)+home.sections.filter{it!==chosen&&QuickPicksShelf.lendsSongs(it)}
        val tracks=shelves.flatMap{it.items.filterIsInstance<SongItem>()}
            .filter{(it.duration?:0)<=QuickPicksShelf.SONG_MAX_SEC}.distinctBy{it.id}.take(30).map{it.track()}
        return Page(tracks,home.continuation==null) to (chosen?.title?:"추천 선반 없음")
    }
    override fun close()=client.close()
}
