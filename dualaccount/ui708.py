#!/usr/bin/env python3
"""7.08: use the existing dedicated CAL settings service and native single-choice list."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:150],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):
    p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100707","versionCode = 100708")
edit(g,'versionName = "7.07"','versionName = "7.08"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.07","Polaris 7.08")
    if s!=t:p.write_text(t)

# Keep the same preferences and radio-only EQ observer. An explicit setter
# lets the actual selected row choose a level rather than cycle four times.
p=host/"polaris/RadioBass702.kt"
edit(p,'    fun cycle(ctx:Context):Level=read(ctx).next().also{prefs(ctx).edit().putString("level",it.name).apply();changes.value++}',
'''    fun set(ctx:Context,level:Level):Level {
        if(read(ctx)!=level){
            prefs(ctx).edit().putString("level",level.name).apply()
            changes.value++
        }
        return level
    }
    fun cycle(ctx:Context):Level=set(ctx,read(ctx).next())''')

# The pinned InterTune already has a dedicated category.SETTINGS service
# and a guarded pending-intent receiver. Do NOT change the global experimental
# flag, playback service, four tabs or search layout.
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'if (Unreleased.AUTO_REWORK) withSettings(params) else params','withSettings(params)')
s=one(s,'''        }.onFailure { Log.w(TAG, "No settings for the car", it) }''','''            PolarisErrorReport.record("AA708 settings root intent published")
        }.onFailure {
            Log.w(TAG, "No settings for the car", it)
            PolarisErrorReport.record("AA708 settings root intent error="+it.javaClass.simpleName)
        }''')
# Temporary legacy compatibility: return exactly the working 7.05 actionable
# row, rather than a directory with another dead/nonplayable row. A legacy
# play-by-ID may still make the host show its now-playing screen. The native
# settings service and CAL screen below never issue that transport request.
s=one(s,'''                AaRoutes705.BASS -> CarSearch.page(listOf(bassItem705(true)),page,pageSize)
''','')
a=s.index('    private fun bassItem705(detail:Boolean=false):MediaItem {')
b=s.index('    private fun polaris613Home(',a)
s=s[:a]+'''    private fun bassItem705():MediaItem {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(context)
        return MediaItem.Builder().setMediaId(AaRoutes705.BASS)
            .setMediaMetadata(MediaMetadata.Builder().setTitle("라디오 저음줄임")
                .setSubtitle(level.label).setArtworkUri(drawableUri(R.drawable.auto_settings))
                .setIsBrowsable(false).setIsPlayable(true)
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
    }

'''+s[b:]
s=one(s,'        if(AaRoutes705.bassItem(mediaId))return@future LibraryResult.ofItem(bassItem705(mediaId==AaRoutes705.BASS_DETAIL),null)',
'        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(bassItem705(),null)')
a=s.index('        if(request!=null && AaRoutes705.bassItem(request.mediaId)) {')
b=s.index('        voiceRadio706?.cancel()',a)
s=s[:a]+'''        if(request?.mediaId==AaRoutes705.BASS) {
            val next=com.dd3boh.outertune.polaris.RadioBass702.cycle(context)
            PolarisErrorReport.record("AA708 Settings legacy fallback set="+next.name+" source="+controller.packageName)
            (mediaSession as? MediaLibrarySession)?.let { library ->
                library.notifyChildrenChanged(AaRoutes705.SETTINGS,1,null)
                library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,1,null)
            }
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Legacy setting applied; no media to load"))
        }
        if(request?.mediaId==AaRoutes705.BASS_DETAIL)
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Stale settings item"))
'''+s[b:]
assert 'EXTRAS_KEY_APPLICATION_PREFERENCES_USING_CAR_APP_LIBRARY_INTENT' in s
assert 'AutoSettingsLink.forCar(context)' in s
p.write_text(s)

p=host/"playback/AutoSettings.kt"
s=p.read_text()
s=one(s,'    override fun onCreateSession(sessionInfo: SessionInfo): Session = object : Session() {',
'''    override fun onCreateSession(sessionInfo: SessionInfo): Session = object : Session() {''')
s=one(s,'        override fun onCreateScreen(intent: Intent): Screen = AutoSettingsScreen(carContext)',
'''        override fun onCreateScreen(intent: Intent): Screen {
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA708 settings service screen api="+carContext.carAppApiLevel)
            return RadioSettings702Screen(carContext)
        }''')
p.write_text(s)
p=host/"playback/AutoSettingsLink.kt"
s=p.read_text()
s=one(s,'        try {\n            super.onReceive(context, intent)',
'''        try {
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA708 settings intent received")
            super.onReceive(context, intent)
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA708 settings intent dispatched")''')
s=one(s,'            Log.w("AutoSettings", "The car would not open the settings", e)',
'''            Log.w("AutoSettings", "The car would not open the settings", e)
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA708 settings host rejected="+e.javaClass.simpleName+" "+e.message.orEmpty().take(180))''')
p.write_text(s)

# Shared native screen for both the dedicated host settings link and the
# existing CAL Home Settings row. The selection listener is on ItemList,
# not a row play callback, just like InterTune's native audio-quality screen.
p=host/"playback/AutoCar.kt"
s=p.read_text()
a=s.index('internal class RadioSettings702Screen(carContext:CarContext):Screen(carContext){')
# Replace only the final screen class, without assuming its old logging.
b=s.index('\n}',a)+len('\n}')
s=s[:a]+'''internal class RadioSettings702Screen(carContext:CarContext):Screen(carContext){
    private val levels=listOf(
        com.dd3boh.outertune.polaris.RadioBass702.Level.OFF,
        com.dd3boh.outertune.polaris.RadioBass702.Level.WEAK,
        com.dd3boh.outertune.polaris.RadioBass702.Level.MEDIUM,
        com.dd3boh.outertune.polaris.RadioBass702.Level.STRONG
    )
    @Suppress("DEPRECATION")
    override fun onGetTemplate():Template = safely {
        val current=com.dd3boh.outertune.polaris.RadioBass702.read(carContext)
        val list=ItemList.Builder()
        levels.forEach { level -> list.addItem(Row.Builder().setTitle(level.label).build()) }
        list.setSelectedIndex(levels.indexOf(current))
        list.setOnSelectedListener { index ->
            levels.getOrNull(index)?.let { level ->
                com.dd3boh.outertune.polaris.RadioBass702.set(carContext,level)
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA708 settings selected="+level.name)
                invalidate()
            }
        }
        val template=ListTemplate.Builder()
        if(carContext.carAppApiLevel>=7){
            template.setHeader(Header.Builder().setTitle("라디오 저음줄임").setStartHeaderAction(Action.BACK).build())
        }else{
            template.setTitle("라디오 저음줄임").setHeaderAction(Action.BACK)
        }
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA708 selectable settings template current="+current.name)
        template.setSingleList(list.build()).build()
    }
}'''+s[b:]
p.write_text(s)

# Verify manifest registration, not just class presence.
manifest=ET.parse(root/"app/src/main/AndroidManifest.xml").getroot()
ns="{http://schemas.android.com/apk/res/android}"
services=manifest.findall("./application/service")
setting=[node for node in services if node.get(ns+"name","").endswith(".AutoSettingsService")]
assert len(setting)==1
assert setting[0].get(ns+"exported")=="true"
assert any(c.get(ns+"name")=="androidx.car.app.category.SETTINGS" for c in setting[0].findall("./intent-filter/category"))
assert any(c.get(ns+"name","").endswith(".AutoSettingsReceiver") for c in manifest.findall("./application/receiver"))
assert 'setOnSelectedListener' in s and 'setSelectedIndex' in s
assert 'if (Unreleased.AUTO_REWORK) withSettings(params) else params' not in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
print("PASS 7.08 source gates: release root Settings intent, dedicated SETTINGS service, single-choice ListTemplate, shared radio preference, working legacy fallback; no MusicService change")
