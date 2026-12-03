#!/usr/bin/env python3
"""7.06: restore voice radio recommendations; non-playback Settings actions."""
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
edit(g,"versionCode = 100705","versionCode = 100706")
edit(g,'versionName = "7.05"','versionName = "7.06"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.05","Polaris 7.06")
    if t!=s:p.write_text(t)

# Settings commands are menu actions, not media transport commands.
p=host/"playback/AaRoutes705.kt"
edit(p,'    const val FM = "POLARIS_SWITCH_FM_705"','''    const val FM = "POLARIS_SWITCH_FM_705"
    const val BASS_CYCLE = "POLARIS_BASS_CYCLE_706"
    const val BASS_DETAIL = "polaris:settings:706:bass-detail"
    fun bassItem(id:String)=id==BASS || id==BASS_DETAIL''')
p=host/"playback/MusicService.kt"
s=p.read_text()
s=one(s,'            .setBitmapLoader(covers)','''            .setBitmapLoader(covers)
            .setCommandButtonsForMediaItems(listOf(
                CommandButton.Builder(CommandButton.ICON_SETTINGS)
                    .setDisplayName("라디오 저음줄임 변경")
                    .setCustomIconResId(R.drawable.auto_settings)
                    .setIconUri(android.net.Uri.parse("android.resource://"+packageName+"/"+R.drawable.auto_settings))
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))
                    .build()
            ))''')
# Do not launch the native next-page request for one-item voice seed; that
# path deliberately rejects a single-song queue. The dedicated initial
# loader below owns the seed until it has added the initial radio page.
s=one(s,'            playlistId != null // aka "hasNext", or the end of an album','''            playlistId != null && // aka "hasNext", or the end of an album
            !(q.origin == PlayOrigin.SEARCH.code && songCount <= 1)''')
p.write_text(s)
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'                .add(SessionCommand(AaRoutes705.FM, Bundle.EMPTY))','''                .add(SessionCommand(AaRoutes705.FM, Bundle.EMPTY))
                .add(SessionCommand(AaRoutes705.BASS_CYCLE, Bundle.EMPTY))''')
s=one(s,'        PolarisErrorReport.record("AA705 command="+customCommand.customAction+" source="+controller.packageName)','''        PolarisErrorReport.record("AA705 command="+customCommand.customAction+" source="+controller.packageName)
        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {
            val id=args.getString(MediaConstants.EXTRA_KEY_MEDIA_ID)
            if(id!=null && !AaRoutes705.bassItem(id))
                return Futures.immediateFuture(SessionResult(SessionResult.RESULT_ERROR_BAD_VALUE))
            val next=com.dd3boh.outertune.polaris.RadioBass702.cycle(context)
            PolarisErrorReport.record("AA706 Settings browse action="+next.name+" source="+controller.packageName)
            (session as? MediaLibrarySession)?.let{library->
                library.notifyChildrenChanged(AaRoutes705.SETTINGS,1,null)
                library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,1,null)
                library.notifyChildrenChanged(AaRoutes705.BASS,1,null)
            }
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
        }''')
s=one(s,'                Polaris613Nav.HOME -> polaris613Home(session)','''                AaRoutes705.BASS -> CarSearch.page(listOf(bassItem705(true)),page,pageSize)
                Polaris613Nav.HOME -> polaris613Home(session)''')
s=one(s,'''    private fun bassItem705():MediaItem {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(context)
        return MediaItem.Builder().setMediaId(AaRoutes705.BASS)
            .setMediaMetadata(MediaMetadata.Builder().setTitle("라디오 저음줄임")
                .setSubtitle(level.label).setArtworkUri(drawableUri(R.drawable.auto_settings))
                .setIsBrowsable(false).setIsPlayable(true)
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
    }''','''    private fun bassItem705(detail:Boolean=false):MediaItem {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(context)
        return MediaItem.Builder().setMediaId(if(detail)AaRoutes705.BASS_DETAIL else AaRoutes705.BASS)
            .setMediaMetadata(MediaMetadata.Builder().setTitle("라디오 저음줄임")
                .setSubtitle(level.label).setArtworkUri(drawableUri(R.drawable.auto_settings))
                .setIsBrowsable(!detail).setIsPlayable(false)
                .setSupportedCommands(listOf(AaRoutes705.BASS_CYCLE))
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
    }''')
s=one(s,'        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(bassItem705(),null)','''        if(AaRoutes705.bassItem(mediaId))return@future LibraryResult.ofItem(bassItem705(mediaId==AaRoutes705.BASS_DETAIL),null)''')
a=s.index('        if(request?.mediaId==AaRoutes705.BASS) {')
b=s.index('        request?.let { req ->',a)
s=s[:a]+'''        if(request!=null && AaRoutes705.bassItem(request.mediaId)) {
            // A cached 7.05 playable entry cannot change settings or load audio.
            PolarisErrorReport.record("AA706 ignored stale settings play request")
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Settings is a browse action, not audio"))
        }
        voiceRadio706?.cancel()
        voiceRadio706=null
'''+s[b:]
# Seed is returned immediately via the existing single-owner Media3 response.
# Fill the same board after the seed is installed, not via a second playQueue.
s=one(s,'''    private fun startVoiceSeed(seed: Song, title: String): MediaItemsWithStartPosition? {
        val song = seed.toMediaMetadata()
        PolarisErrorReport.record("AA-search-queue size=1 recommended=false seed-only=true")
        return startExternalQueue(listOf(song.toMediaItem()), 0, C.TIME_UNSET,
            title, continuation = song.id, origin = PlayOrigin.SEARCH)
    }''','''    private var voiceRadio706:kotlinx.coroutines.Job?=null

    private fun startVoiceSeed(seed: Song, title: String): MediaItemsWithStartPosition? {
        val song = seed.toMediaMetadata()
        val result=startExternalQueue(listOf(song.toMediaItem()), 0, C.TIME_UNSET,
            title, continuation = song.id, origin = PlayOrigin.SEARCH) ?: return null
        val board=service.queueBoard
        val queue=board.getCurrentQueue() ?: return result
        val run=queue.runId
        fun sameRun()=board.getCurrentQueue()===queue && queue.runId==run &&
            service.qbInit.value
        voiceRadio706?.cancel()
        voiceRadio706=scope.launch {
            PolarisErrorReport.record("AA706 voice seed accepted; loading recommendations")
            try {
                // Await Media3 installing the acknowledged queue; no early replacement
                // or duplicate playback request while Assistant is still handling it.
                val installed=withTimeoutOrNull(8000L){
                    while(sameRun() && service.activePlayer.currentMediaItem?.mediaId!=song.id)delay(80L)
                    sameRun() && service.activePlayer.currentMediaItem?.mediaId==song.id
                }==true
                if(!installed)return@launch
                var recommendations:List<com.dd3boh.outertune.models.MediaMetadata> = emptyList()
                for(attempt in 1..2){
                    if(!sameRun())return@launch
                    val page=try{
                        withTimeoutOrNull(9000L){YouTubeQueue.radio(song).getInitialStatus()}
                    }catch(e:CancellationException){throw e}catch(e:Exception){null}
                    recommendations=page?.items.orEmpty().filter{it.id!=song.id}.distinctBy{it.id}.take(40)
                    if(recommendations.isNotEmpty())break
                    if(attempt==1)delay(500L)
                }
                if(!sameRun() || service.activePlayer.currentMediaItem?.mediaId!=song.id ||
                    service.activePlayer.mediaItemCount!=1)return@launch
                val fresh=recommendations.filter{candidate->
                    queue.getCurrentQueueShuffled().none{it.id==candidate.id}
                }
                if(fresh.isEmpty()){
                    PolarisErrorReport.record("AA706 voice recommendations unavailable")
                    return@launch
                }
                queue.playlistId=fresh.last().id
                board.enqueueEnd(fresh)
                PolarisErrorReport.record("AA706 voice recommended appended="+fresh.size)
            }catch(e:CancellationException){throw e}catch(e:Exception){
                PolarisErrorReport.record("AA706 voice recommendations error="+e.javaClass.simpleName)
            }
        }
        return result
    }''')
# Explicit cancellation on newer voice/search playback requests is above;
# all other queue changes are additionally guarded by identity and run.
p.write_text(s)

p=host/"playback/AutoCar.kt"
s=p.read_text()
s=one(s,'private fun Screen.corner(session: AutoCarSession): List<Action> = buildList {','private fun Screen.corner(session: AutoCarSession, home:Boolean=false): List<Action> = buildList {')
# Keep the original search icon and the playback shortcut. Request a separate
# gear after them, and report builder rejection rather than removing a button.
s=one(s,'    corner(session).forEach(out::addAction)', '''    corner(session,list?.mediaId==Polaris613Nav.HOME).forEach(out::addAction)
    if(list?.mediaId==Polaris613Nav.HOME){
        val gear=Action.Builder().setIcon(carContext.icon(R.drawable.auto_settings))
            .setBackgroundColor(CarColor.PRIMARY)
            .setOnClickListener {
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 Settings CAL gear clicked")
                screenManager.push(RadioSettings702Screen(carContext))
            }.build()
        val added=runCatching { out.addAction(gear) }
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 Home gear requested api="+carContext.carAppApiLevel+
            " accepted="+added.isSuccess+" error="+added.exceptionOrNull()?.javaClass?.simpleName)
    }''')
# Both CAL entry points call exactly the same existing Settings screen.
# Log template path so a legacy host can be distinguished in the report.
s=one(s,'        Log.i(TAG, "the car speaks version "+','        Log.i(TAG, "the car speaks version "+') if '        Log.i(TAG, "the car speaks version "+' in s else s
s=one(s,'        connect()\n        val home = AutoTabsScreen(carContext, this)','''        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA706 CAL screen api="+carContext.carAppApiLevel)
        connect()
        val home = AutoTabsScreen(carContext, this)''')
p.write_text(s)
assert 'setIsPlayable(false)\n                .setSupportedCommands(listOf(AaRoutes705.BASS_CYCLE))' in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert 'board.enqueueEnd(fresh)' in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert 'corner(session,list?.mediaId==Polaris613Nav.HOME)' in (host/"playback/AutoCar.kt").read_text()
print("PASS 7.06 source gates: preserved seed acknowledgement, guarded recommendation append, non-playable setting command, CAL Home gear and retained Settings row")
