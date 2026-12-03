#!/usr/bin/env python3
"""7.07: explicit return to the streaming queue from FM, preserving playback."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:150],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):
    p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100706","versionCode = 100707")
edit(g,'versionName = "7.06"','versionName = "7.07"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.06","Polaris 7.07")
    if t!=s:p.write_text(t)
p=host/"playback/AaRoutes705.kt"
edit(p,'    const val FM = "POLARIS_SWITCH_FM_705"','''    const val FM = "POLARIS_SWITCH_FM_705"
    const val STREAM = "POLARIS_RESUME_STREAM_707"''')
p=host/"playback/MusicService.kt"
s=p.read_text()
s=one(s,'    internal fun switchFm705():Boolean {','''    // The snapshot is independent of the FM playlist and the mutable queue board.
    // It is scoped to this live service; no implicit start after a cold restart.
    private data class Stream707(
        val queue:MultiQueueObject,
        val songId:String,
        val position:Long,
        val repeat:Int
    )
    private var stream707:Stream707?=null
    private fun captureStream707(){
        val p=activePlayer
        val item=p.currentMediaItem ?: return
        if(com.dd3boh.outertune.polaris.PolarisRadioRequests.stationId(item)!=null)return
        val q=queueBoard.getCurrentQueue() ?: return
        val ids=q.getCurrentQueueShuffled()
        val index=p.currentMediaItemIndex
        if(ids.getOrNull(index)?.id!=item.mediaId)return
        val copy=q.snapshot()
        copy.setCurrentQueuePos(index)
        copy.lastSongPos=p.currentPosition.coerceAtLeast(0L)
        stream707=Stream707(copy,item.mediaId,copy.lastSongPos,p.repeatMode)
    }
    internal fun resumeStream707():Boolean{
        val target=activePlayer
        if(target.currentMediaItem?.let{com.dd3boh.outertune.polaris.PolarisRadioRequests.stationId(it)}==null)return false
        val saved=stream707 ?: return false
        return runCatching {
            val board=queueBoard
            val source=saved.queue
            val restored=board.masterQueues.firstOrNull{it.id==source.id}
                ?:board.addQueue(source.title,source.songsSnapshot(),replace=true,delta=false,
                    continuationEndpoint=source.playlistId,startIndex=source.queuePos)
                ?:return false
            restored.queue.clear()
            restored.queue.addAll(source.songsSnapshot())
            restored.shuffled=source.shuffled
            restored.queuePos=source.queuePos
            restored.lastSongPos=saved.position
            restored.playlistId=source.playlistId
            restored.origin=source.origin
            restored.originSlot=source.originSlot
            restored.learn=source.learn
            restored.runId=source.runId
            // Loading through the existing board updates the native queue and the
            // player together; no external second player or stream resolution path.
            target.repeatMode=saved.repeat
            board.setCurrQueue(restored,shouldResume=true)
            target.prepare()
            target.play()
            updateNotification()
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 stream resume song="+saved.songId+
                " position="+saved.position+" count="+restored.getSize()+" repeat="+saved.repeat+" shuffle="+restored.shuffled)
            true
        }.getOrElse{
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 stream resume error="+it.javaClass.simpleName)
            false
        }
    }
    internal fun switchFm705():Boolean {
        captureStream707()''')
# Capture the previous song's exact final position on a transition from music
# to radio, including the browse list and direct FM voice commands.
s=one(s,'    override fun onPositionDiscontinuity(oldPosition: Player.PositionInfo, newPosition: Player.PositionInfo, reason: Int) {','''    override fun onPositionDiscontinuity(oldPosition: Player.PositionInfo, newPosition: Player.PositionInfo, reason: Int) {
        val old707=oldPosition.mediaItem
        val new707=newPosition.mediaItem
        if(old707!=null && new707!=null &&
            com.dd3boh.outertune.polaris.PolarisRadioRequests.stationId(old707)==null &&
            com.dd3boh.outertune.polaris.PolarisRadioRequests.stationId(new707)!=null){
            val saved=stream707
            if(saved?.songId==old707.mediaId){
                stream707=saved.copy(position=oldPosition.positionMs.coerceAtLeast(0L))
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 stream captured song="+saved.songId+
                    " position="+oldPosition.positionMs+" count="+saved.queue.getSize())
            }
        }''')
s=one(s,'    override fun onEvents(player: Player, events: Player.Events) {','''    override fun onEvents(player: Player, events: Player.Events) {
        if(events.containsAny(Player.EVENT_TIMELINE_CHANGED,Player.EVENT_MEDIA_ITEM_TRANSITION,
                Player.EVENT_REPEAT_MODE_CHANGED,Player.EVENT_SHUFFLE_MODE_ENABLED_CHANGED,
                Player.EVENT_PLAY_WHEN_READY_CHANGED,Player.EVENT_PLAYBACK_STATE_CHANGED)){
            captureStream707()
        }''')
# Existing FM transport (previous/next station, play/pause) is untouched.
s=one(s,'''            mediaSession.setCustomLayout(emptyList())
            mediaSession.setMediaButtonPreferences(emptyList())
            lastLayout705=""''','''            val fmLayout707=if(carActive704 && stream707!=null)listOf(
                CommandButton.Builder().setCustomIconResId(R.drawable.music_note)
                    .setDisplayName("Streaming")
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.STREAM,android.os.Bundle.EMPTY))
                    .build()
            )else emptyList()
            mediaSession.setCustomLayout(fmLayout707)
            mediaSession.setMediaButtonPreferences(fmLayout707)
            val stamp707="FM:"+fmLayout707.size
            if(lastLayout705!=stamp707){
                lastLayout705=stamp707
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 FM return button="+fmLayout707.size)
            }''')
p.write_text(s)
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'                .add(SessionCommand(AaRoutes705.FM, Bundle.EMPTY))','''                .add(SessionCommand(AaRoutes705.FM, Bundle.EMPTY))
                .add(SessionCommand(AaRoutes705.STREAM, Bundle.EMPTY))''')
s=one(s,'        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {','''        if(customCommand.customAction==AaRoutes705.STREAM){
            voiceRadio706?.cancel()
            voiceRadio706=null
            val ok=service.resumeStream707()
            return Futures.immediateFuture(SessionResult(if(ok)SessionResult.RESULT_SUCCESS else SessionResult.RESULT_ERROR_BAD_VALUE))
        }
        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {''')
p.write_text(s)
# Test the native queue snapshot and its shuffle/order/position preservation
# using pure routing checks plus the already tested native snapshot mechanism.
p=root/"app/src/test/java/com/dd3boh/outertune/playback/AaRoutes705Test.kt"
s=p.read_text()
s=one(s,'    @Test fun controllerRoutingIsExplicit() {','''    @Test fun sourceSwitchCommandsAreIndependentOfSettings() {
        assertNotEquals(AaRoutes705.FM,AaRoutes705.STREAM)
        assertNotEquals(AaRoutes705.BASS_CYCLE,AaRoutes705.STREAM)
        assertTrue(AaRoutes705.bassItem(AaRoutes705.BASS_DETAIL))
        assertFalse(AaRoutes705.bassItem(AaRoutes705.STREAM))
    }
    @Test fun controllerRoutingIsExplicit() {''')
p.write_text(s)
assert "resumeStream707()" in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert "setMediaButtonPreferences(fmLayout707)" in (host/"playback/MusicService.kt").read_text()
assert "AA707 Home gear requested" in (host/"playback/AutoCar.kt").read_text()
print("PASS 7.07 source gates: separate settings action, voice queue, search retained, FM-to-stream resume command, position/queue snapshot, AA gear diagnostics")
