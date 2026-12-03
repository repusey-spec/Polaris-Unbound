#!/usr/bin/env python3
"""7.05: repair AA release/session routing and the two Settings browse paths."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:160],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):
    p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100704","versionCode = 100705")
edit(g,'versionName = "7.04"','versionName = "7.05"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.04","Polaris 7.05")
    if t!=s:p.write_text(t)

# Shared routing identifiers, with legacy folder compatibility.
route=host/"playback/AaRoutes705.kt"
route.write_text('''package com.dd3boh.outertune.playback

internal object AaRoutes705 {
    const val SETTINGS = "polaris:settings:705"
    const val LEGACY_SETTINGS = "polaris:settings:703"
    const val BASS = "polaris:settings:705:bass"
    const val FM = "POLARIS_SWITCH_FM_705"
    fun settings(id:String) = id==SETTINGS || id==LEGACY_SETTINGS
    fun carPackage(name:String) = name=="com.google.android.projection.gearhead" ||
        name=="com.google.android.car" || name=="com.android.car.media"
}
''')
test=root/"app/src/test/java/com/dd3boh/outertune/playback/AaRoutes705Test.kt"
test.write_text('''package com.dd3boh.outertune.playback

import org.junit.Test
import org.junit.Assert.*

class AaRoutes705Test {
    @Test fun browserIdsAreDistinctAndOldFolderStillWorks() {
        assertTrue(AaRoutes705.settings(AaRoutes705.SETTINGS))
        assertTrue(AaRoutes705.settings(AaRoutes705.LEGACY_SETTINGS))
        assertFalse(AaRoutes705.settings(AaRoutes705.BASS))
        assertFalse(AaRoutes705.settings("polaris:radio:v613"))
    }
    @Test fun controllerRoutingIsExplicit() {
        assertTrue(AaRoutes705.carPackage("com.google.android.projection.gearhead"))
        assertFalse(AaRoutes705.carPackage("app.hush.music.polarisradio.debug"))
        assertFalse(AaRoutes705.carPackage("com.google.android.projection.gearhead.fake"))
    }
}
''')

p=host/"playback/MusicService.kt"
s=p.read_text()
# In the pinned engine this observer is gated by AUTO_REWORK=BuildConfig.DEBUG.
# Enable only the observer in release; do not enable unrelated experimental flags.
s=one(s,'if (Unreleased.AUTO_REWORK) carType.observeForever(carWatch)','carType.observeForever(carWatch)')
s=one(s,'if (Unreleased.AUTO_REWORK) carType.removeObserver(carWatch)','carType.removeObserver(carWatch)')
s=one(s,'    private val carActive704 get()=inCar||calSessions704>0','''    private val aaControllers705=mutableSetOf<androidx.media3.session.MediaSession.ControllerInfo>()
    internal val carActive704 get()=inCar||calSessions704>0||aaControllers705.isNotEmpty()
    private var lastLayout705=""
    internal fun carController705(controller:androidx.media3.session.MediaSession.ControllerInfo, connected:Boolean){
        if(!AaRoutes705.carPackage(controller.packageName))return
        if(connected)aaControllers705.add(controller) else aaControllers705.remove(controller)
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 controller "+controller.packageName+" connected="+connected+" active="+carActive704)
        if(::mediaSession.isInitialized){
            updateNotification()
            if(connected)refreshLikes702()
        }
    }
    internal fun switchFm705():Boolean {
        val slots=com.dd3boh.outertune.polaris.PolarisRadioLayout(this).slots().filterNotNull()
        val id=com.dd3boh.outertune.polaris.Polaris613Nav.recent(this).firstOrNull{it in slots}
            ?:slots.firstOrNull()
        if(id==null){
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 FM no configured station")
            return false
        }
        return runCatching {
            val target=activePlayer
            com.dd3boh.outertune.polaris.PolarisRadioPlaylist.set(target,this,
                com.dd3boh.outertune.polaris.PolarisRadioRequests.queueItem(id))
            target.prepare()
            target.play()
            updateNotification()
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 FM selected="+id)
            true
        }.getOrElse{
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 FM error="+it.javaClass.simpleName)
            false
        }
    }''')
s=one(s,'        android.util.Log.i("PolarisAA704","CAL attached count="+calSessions704)','        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 CAL attached count="+calSessions704)')
s=one(s,'            if (::mediaSession.isInitialized) updateNotification()\n        }\n    }','''            if (::mediaSession.isInitialized) {
                updateNotification()
                if(now)refreshLikes702()
            }
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 projection type="+type+" active="+carActive704)
        }
    }''')
# Update both Media3 preferences and the legacy platform custom layout.
s=one(s,'            mediaSession.setCustomLayout(emptyList())','''            mediaSession.setCustomLayout(emptyList())
            mediaSession.setMediaButtonPreferences(emptyList())
            lastLayout705=""''')
s=one(s,'                else if(button!=MediaControlButton.LIKE)listOf(mediaControlButton(button))','''                else if(button==MediaControlButton.RADIO){
                    listOf(CommandButton.Builder(CommandButton.ICON_RADIO)
                        .setDisplayName("FM Radio")
                        .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.FM,android.os.Bundle.EMPTY)).build())
                }
                else if(button!=MediaControlButton.LIKE)listOf(mediaControlButton(button))''')
s=one(s,'''            android.util.Log.d("PolarisAA704","AA layout commands="+layout.map{it.sessionCommand?.customAction})
            mediaSession.setCustomLayout(layout)
        }else mediaSession.setCustomLayout(buttons.map(::mediaControlButton))''','''            val fingerprint=layout.joinToString(","){it.sessionCommand?.customAction.orEmpty()}
            if(fingerprint!=lastLayout705){
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 layout car=true commands="+fingerprint)
                lastLayout705=fingerprint
            }
            mediaSession.setCustomLayout(layout)
            mediaSession.setMediaButtonPreferences(layout)
        }else {
            val layout=buttons.map(::mediaControlButton)
            val fingerprint="fallback:"+layout.joinToString(","){it.sessionCommand?.customAction.orEmpty()}
            if(fingerprint!=lastLayout705){
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 layout car="+carActive704+" "+fingerprint)
                lastLayout705=fingerprint
            }
            mediaSession.setCustomLayout(layout)
            mediaSession.setMediaButtonPreferences(layout)
        }''')
p.write_text(s)

p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'        PolarisErrorReport.record("AA-controller-disconnect package=" + controller.packageName)','''        service.carController705(controller,false)
        PolarisErrorReport.record("AA-controller-disconnect package=" + controller.packageName)''')
s=one(s,'    override fun onCustomCommand(\n','''    override fun onPostConnect(session: MediaSession, controller: MediaSession.ControllerInfo) {
        super.onPostConnect(session, controller)
        service.carController705(controller,true)
    }

    override fun onCustomCommand(
''')
s=one(s,'                .add(SessionCommand(CarPlaybackMode704.COMMAND, Bundle.EMPTY))','''                .add(SessionCommand(CarPlaybackMode704.COMMAND, Bundle.EMPTY))
                .add(SessionCommand(AaRoutes705.FM, Bundle.EMPTY))''')
s=one(s,'        if(customCommand.customAction == CarPlaybackMode704.COMMAND) {','''        PolarisErrorReport.record("AA705 command="+customCommand.customAction+" source="+controller.packageName)
        if(customCommand.customAction==AaRoutes705.FM ||
            (customCommand.customAction==MediaSessionConstants.ACTION_TOGGLE_START_RADIO &&
                (AaRoutes705.carPackage(controller.packageName) ||
                    (service.carActive704 && controller.packageName!=context.packageName)))) {
            val ok=service.switchFm705()
            return Futures.immediateFuture(SessionResult(if(ok)SessionResult.RESULT_SUCCESS else SessionResult.RESULT_ERROR_UNKNOWN))
        }
        if(customCommand.customAction == CarPlaybackMode704.COMMAND) {''')
s=one(s,'            Log.i("PolarisAA704","Playback mode="+next.name)','            PolarisErrorReport.record("AA705 mode="+next.name)')
s=one(s,'browsableMediaItem("polaris:settings:703","Settings",null,','browsableMediaItem(AaRoutes705.SETTINGS,"Settings",null,')
# Explicit MediaLibrary fallback, including onGetItem and action resolution.
s=one(s,'                Polaris613Nav.HOME -> polaris613Home(session)','''                AaRoutes705.SETTINGS, AaRoutes705.LEGACY_SETTINGS -> {
                    PolarisErrorReport.record("AA705 Settings browser source="+browser.packageName)
                    CarSearch.page(listOf(bassItem705()),page,pageSize)
                }
                Polaris613Nav.HOME -> polaris613Home(session)''')
s=one(s,'    private fun polaris613Home(session: MediaLibrarySession): List<MediaItem> {','''    private fun bassItem705():MediaItem {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(context)
        return MediaItem.Builder().setMediaId(AaRoutes705.BASS)
            .setMediaMetadata(MediaMetadata.Builder().setTitle("라디오 저음줄임")
                .setSubtitle(level.label).setArtworkUri(drawableUri(R.drawable.auto_settings))
                .setIsBrowsable(false).setIsPlayable(true)
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
    }

    private fun polaris613Home(session: MediaLibrarySession): List<MediaItem> {''')
s=one(s,'        if (mediaId in listOf(Polaris613Nav.HOME,Polaris613Nav.RADIO,','''        if(AaRoutes705.settings(mediaId)) return@future LibraryResult.ofItem(
            browsableMediaItem(mediaId,"Settings",null,drawableUri(R.drawable.auto_settings),
                MediaMetadata.MEDIA_TYPE_FOLDER_MIXED),null)
        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(bassItem705(),null)
        if (mediaId in listOf(Polaris613Nav.HOME,Polaris613Nav.RADIO,''')
# Legacy browser can only send a play-by-ID for a selectable row. Consume the
# explicit setting action and deliberately refuse to load it as audio.
s=one(s,'        val request = mediaItems.firstOrNull()\n        request?.let { req ->','''        val request = mediaItems.firstOrNull()
        if(request?.mediaId==AaRoutes705.BASS) {
            val next=com.dd3boh.outertune.polaris.RadioBass702.cycle(context)
            PolarisErrorReport.record("AA705 Settings browser set="+next.name+" source="+controller.packageName)
            (mediaSession as? MediaLibrarySession)?.let { library ->
                library.notifyChildrenChanged(AaRoutes705.SETTINGS,1,null)
                library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,1,null)
            }
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Setting applied; no media to load"))
        }
        request?.let { req ->''')
p.write_text(s)

p=host/"playback/AutoCar.kt"
s=p.read_text()
s=one(s,'    if(item.mediaId=="polaris:settings:703"){','    if(AaRoutes705.settings(item.mediaId)){')
s=one(s,'if(item.mediaId=="polaris:settings:703")carContext.icon','if(AaRoutes705.settings(item.mediaId))carContext.icon')
s=one(s,'        Log.i("PolarisAA704","Opening Settings via CAL")','        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 Settings CAL open")')
s=one(s,'        Log.i("PolarisAA704","Settings render level="+level.name)','        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 Settings CAL render="+level.name)')
s=one(s,'                Log.i("PolarisAA704","Radio bass="+next.name)','                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 Settings CAL set="+next.name)')
p.write_text(s)
assert "if (Unreleased.AUTO_REWORK) carType.observeForever" not in (host/"playback/MusicService.kt").read_text()
assert "AaRoutes705.SETTINGS, AaRoutes705.LEGACY_SETTINGS ->" in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert "MediaControlButton.REPEAT)emptyList()" in (host/"playback/MusicService.kt").read_text()
assert "setMediaButtonPreferences(layout)" in (host/"playback/MusicService.kt").read_text()
print("PASS 7.05 source gates: release AA observer, actual controller lifecycle, platform/media3 buttons, both Settings paths, FM station route, persisted diagnostics")
