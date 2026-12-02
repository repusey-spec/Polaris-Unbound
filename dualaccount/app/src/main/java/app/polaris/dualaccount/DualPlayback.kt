package app.polaris.dualaccount

import android.content.Context
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import com.zionhuang.innertube.YouTube
import com.zionhuang.innertube.models.YouTubeClient
import kotlinx.coroutines.*
import java.net.URI
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

internal object PlaybackPolicy {
    fun videoId(id:String)=id.matches(Regex("[A-Za-z0-9_-]{11}"))
    fun directAudio(url:String?,mime:String):Boolean {
        if(!mime.startsWith("audio/")||url.isNullOrBlank())return false
        val u=runCatching{URI(url)}.getOrNull()?:return false
        val host=u.host?.lowercase()?:return false
        return u.scheme=="https" && u.userInfo==null && (u.port==-1||u.port==443) &&
            (host=="googlevideo.com"||host.endsWith(".googlevideo.com"))
    }
}

@androidx.annotation.OptIn(androidx.media3.common.util.UnstableApi::class)
internal class DualPlayback(
    context:Context,
    private val scope:CoroutineScope,
    private val display:(String,Boolean)->Unit
) {
    private val client=YouTubeClient.VISIONOS
    private val http=DefaultHttpDataSource.Factory().setUserAgent(client.userAgent)
        .setAllowCrossProtocolRedirects(false).setConnectTimeoutMs(10000).setReadTimeoutMs(15000)
    private val player=ExoPlayer.Builder(context)
        .setMediaSourceFactory(DefaultMediaSourceFactory(http)).build()
    private var queue:List<Track> = emptyList()
    private var index=-1
    private var request:Job?=null
    private var generation=0
    private var active=false
    private var released=false
    private var message="재생 대기"
    private val events=ArrayDeque<String>()
    private fun log(line:String){
        if(events.size>=200)events.removeFirst()
        events.addLast(SimpleDateFormat("MM-dd HH:mm:ss",Locale.US).format(Date())+" "+line.take(160))
    }
    fun diagnostics()=events.joinToString("\n")
    private fun update(state:String){
        message=state
        val song=queue.getOrNull(index)
        display(if(song==null)state else song.title+" · "+song.artist+"\n"+state,player.isPlaying)
    }
    init {
        player.setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA)
            .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(),true)
        player.setHandleAudioBecomingNoisy(true)
        player.addListener(object:Player.Listener{
            override fun onPlaybackStateChanged(state:Int){
                if(!active||released)return
                when(state){
                    Player.STATE_BUFFERING->update("버퍼링")
                    Player.STATE_READY->{log("ready durationMs="+player.duration);update(if(player.playWhenReady)"재생 준비 완료" else "일시정지")}
                    Player.STATE_ENDED->{log("ended");if(index+1<queue.size)start(index+1)else{active=false;update("재생 완료")}}
                }
            }
            override fun onIsPlayingChanged(isPlaying:Boolean){
                if(!active||released)return
                if(isPlaying){log("playing");update("재생 중")}
                else if(player.playbackState==Player.STATE_READY)update("일시정지")
            }
            override fun onPlayerError(error:PlaybackException){
                if(!active||released)return
                log("player error code="+error.errorCode)
                update("재생 오류 "+error.errorCode)
            }
        })
    }
    fun play(tracks:List<Track>,position:Int){
        if(position !in tracks.indices)return
        queue=tracks.toList()
        start(position)
    }
    private fun start(position:Int){
        if(released||position !in queue.indices)return
        generation++
        val g=generation
        request?.cancel()
        active=false
        player.stop()
        player.clearMediaItems()
        index=position
        val track=queue[position]
        active=true
        update("스트림 확인 중…")
        log("resolve begin queue="+queue.size+" index="+position+" account=false")
        request=scope.launch {
            try{
                val format=withContext(Dispatchers.IO){
                    withTimeout(25000){
                        check(PlaybackPolicy.videoId(track.id)){"invalid video id"}
                        // This singleton is never used by the two authenticated library instances.
                        check(YouTube.cookie==null&&YouTube.dataSyncId==null){"account isolation"}
                        val answer=YouTube.player(videoId=track.id,client=client,visitorData=null).getOrThrow()
                        if(answer.playabilityStatus.status!="OK")throw PlaybackRefusal(answer.playabilityStatus.status)
                        answer.streamingData?.adaptiveFormats.orEmpty()
                            .filter{PlaybackPolicy.directAudio(it.url,it.mimeType)}
                            .maxByOrNull{it.bitrate} ?: throw PlaybackRefusal("NO_DIRECT_AUDIO")
                    }
                }
                if(g!=generation||released||!active)return@launch
                log("resolve ok client=VISIONOS itag="+format.itag)
                player.setMediaItem(MediaItem.Builder().setUri(requireNotNull(format.url)).setMediaId(track.id).build())
                player.prepare()
                player.play()
            }catch(e:TimeoutCancellationException){
                if(g==generation&&active){log("resolve timeout");update("스트림 확인 시간 초과")}
            }catch(e:CancellationException){throw e}
            catch(e:Exception){
                if(g==generation&&active){
                    val code=if(e is PlaybackRefusal)e.code else e.javaClass.simpleName
                    log("resolve failed "+code)
                    update("재생 불가: "+code)
                }
            }
        }
    }
    fun previous(){if(index>0)start(index-1)else if(index==0)start(0)}
    fun next(){if(index+1 in queue.indices)start(index+1)}
    fun toggle(){
        if(index !in queue.indices||released)return
        if(request?.isActive==true){stop();return}
        if(player.isPlaying){player.pause();update("일시정지")}
        else if(player.playbackState==Player.STATE_READY||player.playbackState==Player.STATE_BUFFERING){
            player.play();update("재생 요청")
        }else start(index)
    }
    fun stop(){
        if(released)return
        generation++;request?.cancel();active=false
        player.stop();player.clearMediaItems();log("stopped");update("중지")
    }
    fun pauseForBackground(){
        if(released)return
        if(request?.isActive==true){stop();return}
        if(player.playWhenReady){player.pause();update("백그라운드 일시정지")}
    }
    fun release(){
        if(released)return
        released=true;active=false;generation++;request?.cancel();player.release()
    }
    private class PlaybackRefusal(raw:String):Exception(){
        val code=raw.takeIf{it.matches(Regex("[A-Z0-9_]{1,60}"))}?:"REFUSED"
    }
}
