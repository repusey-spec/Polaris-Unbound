package app.polaris.dualaccount

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.IBinder
import androidx.media3.common.Player
import androidx.media3.common.PlaybackException
import com.dd3boh.outertune.models.MediaMetadata
import com.dd3boh.outertune.playback.MusicService
import com.dd3boh.outertune.playback.queues.ListQueue
import com.zionhuang.innertube.YouTube

/** No second player: submit the selected list to the unchanged Polaris MusicService. */
@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
internal class EngineBridge(private val context:Context,private val display:(String)->Unit) {
    private var service:MusicService?=null
    private var pending:Pair<List<Track>,Int>?=null
    private val events=ArrayDeque<String>()
    private var bound=false
    private fun log(s:String){if(events.size>=200)events.removeFirst();events.addLast(s.take(150))}
    fun diagnostics()=events.joinToString("\n")
    private fun update(){
        val p=service?.player ?: return
        val title=p.currentMediaItem?.mediaMetadata?.title?.toString().orEmpty()
        val state=when{
            p.isPlaying->"재생 중"
            p.playbackState==Player.STATE_BUFFERING->"버퍼링"
            p.playbackState==Player.STATE_READY->"일시정지"
            p.playbackState==Player.STATE_ENDED->"재생 완료"
            else->"재생 대기"
        }
        display(title+"\n"+state)
    }
    private val listener=object:Player.Listener{
        override fun onEvents(player:Player,events:Player.Events){update()}
        override fun onPlayerError(error:PlaybackException){log("player error code="+error.errorCode);display("재생 오류 "+error.errorCode)}
    }
    private val connection=object:ServiceConnection{
        override fun onServiceConnected(name:ComponentName,binder:IBinder){
            service=(binder as? MusicService.MusicBinder)?.service
            val player=service?.player
            if(player==null){display("Polaris 서비스 연결 실패");return}
            player.addListener(listener)
            log("Polaris MusicService connected")
            val queued=pending;pending=null
            if(queued!=null)play(queued.first,queued.second)else update()
        }
        override fun onServiceDisconnected(name:ComponentName){service=null;display("재생 서비스 연결 끊김")}
    }
    init{
        bound=context.bindService(Intent(context,MusicService::class.java),connection,Context.BIND_AUTO_CREATE)
        if(!bound)display("Polaris 서비스 연결 실패")
    }
    fun play(tracks:List<Track>,index:Int){
        if(index !in tracks.indices)return
        val svc=service
        if(svc==null){pending=tracks.toList() to index;display("재생 서비스 연결 중…");return}
        try{
            applyAuth(context)
            val items=tracks.map{t->MediaMetadata(id=t.id,title=t.title,
                artists=listOf(MediaMetadata.Artist(null,t.artist)),duration=-1,
                thumbnailUrl="https://i.ytimg.com/vi/"+t.id+"/hqdefault.jpg",genre=null)}
            log("native queue size="+items.size+" index="+index+" auth="+(selected(context)?.label?:"none"))
            svc.playQueue(ListQueue(title="Polaris Dual Account",items=items,startIndex=index,songPicked=true),
                playWhenReady=true,replace=true,title="Polaris Dual Account")
        }catch(e:Exception){log("queue error "+e.javaClass.simpleName);display("재생 요청 실패 "+e.javaClass.simpleName)}
    }
    fun previous(){service?.player?.seekToPreviousMediaItem()}
    fun next(){service?.player?.seekToNextMediaItem()}
    fun toggle(){service?.player?.let{if(it.playWhenReady)it.pause()else it.play()}}
    fun stop(){pending=null;service?.player?.stop()}
    fun select(slot:Slot?){stop();context.getSharedPreferences("dual_engine",Context.MODE_PRIVATE).edit().putString("slot",slot?.name).apply();applyAuth(context)}
    fun release(){service?.player?.removeListener(listener);if(bound){context.unbindService(connection);bound=false};service=null}
    companion object{
        fun selected(ctx:Context):Slot?=runCatching{Slot.valueOf(ctx.getSharedPreferences("dual_engine",Context.MODE_PRIVATE).getString("slot","").orEmpty())}.getOrNull()
        fun applyAuth(ctx:Context){
            val a=selected(ctx)?.let{AccountStore.read(ctx,it)}
            YouTube.accountWritesAllowed={false}
            YouTube.useLoginForBrowse=false
            YouTube.cookie=a?.cookie
            YouTube.dataSyncId=a?.dataId
            if(a!=null)YouTube.visitorData=a.visitor
        }
    }
}
