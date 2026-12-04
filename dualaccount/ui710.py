#!/usr/bin/env python3
"""7.10: four explicit bass choices in the active MediaLibrary browser.
No changes to gear, CAL host registration, routing, playback engine or EQ.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:180],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b): p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100709","versionCode = 100710")
edit(g,'versionName = "7.09"','versionName = "7.10"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.09","Polaris 7.10")
    if s!=t:p.write_text(t)

# Each command explicitly identifies a level (including the selected/unselected
# icon variant), rather than cycling or relying on a nullable legacy item ID.
p=host/"playback/BassChoice710.kt"
p.write_text('''package com.dd3boh.outertune.playback

import com.dd3boh.outertune.polaris.RadioBass702.Level

internal object BassChoice710 {
    const val ROOT = "polaris:settings:710:bass"
    const val OPTION = "polaris:settings:710:option:"
    const val APPLY = "polaris:settings:710:apply:"
    const val COMMAND = "POLARIS_BASS_SET_710:"
    val levels = listOf(Level.OFF,Level.WEAK,Level.MEDIUM,Level.STRONG)
    fun option(level:Level)=OPTION+level.name
    fun apply(level:Level)=APPLY+level.name
    fun command(level:Level,selected:Boolean)=COMMAND+level.name+":"+if(selected)"on" else "off"
    val commands get()=levels.flatMap{listOf(command(it,false),command(it,true))}
    fun fromOption(id:String)=levels.firstOrNull{option(it)==id}
    fun fromApply(id:String)=levels.firstOrNull{apply(it)==id}
    fun fromCommand(id:String)=levels.firstOrNull{command(it,false)==id||command(it,true)==id}
    fun choice(id:String)=fromOption(id)?:fromApply(id)
    fun accepts(command:String,item:String?):Boolean {
        val level=fromCommand(command)?:return false
        return item==null||choice(item)==level
    }
}
''')
# Two monochrome circular icons; the host may tint or reposition them.
draw=root/"app/src/main/res/drawable"
for selected in (False,True):
    name="polaris710_radio_"+("on" if selected else "off")
    extra='<path android:fillColor="#FFFFFFFF" android:pathData="M12,8 A4,4 0,1 0,12,16 A4,4 0,1 0,12,8 Z"/>' if selected else ''
    (draw/(name+".xml")).write_text('''<vector xmlns:android="http://schemas.android.com/apk/res/android"
        android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24">
        <path android:fillColor="#00000000" android:strokeColor="#FFFFFFFF" android:strokeWidth="2"
            android:pathData="M12,3 A9,9 0,1 0,12,21 A9,9 0,1 0,12,3 Z"/>
        '''+extra+'''
    </vector>''')

# Advertise item commands in Media3's official command registry. Preserve the
# old command for cached older UI, but do not put it on the four new choices.
p=host/"playback/MusicService.kt"
s=p.read_text()
s=one(s,'''                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))
                    .build()
            ))''','''                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))
                    .build()
            ) + BassChoice710.levels.flatMap { level ->
                listOf(false,true).map { selected ->
                    val icon=if(selected)R.drawable.polaris710_radio_on else R.drawable.polaris710_radio_off
                    CommandButton.Builder(CommandButton.ICON_SETTINGS)
                        .setDisplayName(level.label+(if(selected)" (선택됨)" else " 선택"))
                        .setCustomIconResId(icon)
                        .setIconUri(android.net.Uri.parse("android.resource://"+packageName+"/"+icon))
                        .setSessionCommand(androidx.media3.session.SessionCommand(BassChoice710.command(level,selected),android.os.Bundle.EMPTY))
                        .build()
                }
            })''')
p.write_text(s)
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'                .add(SessionCommand(AaRoutes705.BASS_CYCLE, Bundle.EMPTY))','''                .add(SessionCommand(AaRoutes705.BASS_CYCLE, Bundle.EMPTY))
                .apply { BassChoice710.commands.forEach { add(SessionCommand(it,Bundle.EMPTY)) } }''')
s=one(s,'        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {','''        BassChoice710.fromCommand(customCommand.customAction)?.let { level ->
            val id=args.getString(MediaConstants.EXTRA_KEY_MEDIA_ID)
                ?:args.getString("androidx.media.utils.extras.KEY_CUSTOM_BROWSER_ACTION_MEDIA_ITEM_ID")
            if(!BassChoice710.accepts(customCommand.customAction,id))
                return Futures.immediateFuture(SessionResult(SessionResult.RESULT_ERROR_BAD_VALUE))
            com.dd3boh.outertune.polaris.RadioBass702.set(context,level)
            PolarisErrorReport.record("AA710 selected="+level.name+" via=custom-action source="+controller.packageName)
            (session as? MediaLibrarySession)?.let { refreshBass710(it) }
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS).apply {
                extras.putString("androidx.media.utils.extras.KEY_CUSTOM_BROWSER_ACTION_RESULT_REFRESH_ITEM",id?:BassChoice710.option(level))
            })
        }
        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {''')
# The existing Settings browser now opens a real folder. The new ID prevents
# a host retaining the old playable/cycling media item from version 7.09.
s=one(s,'''                    PolarisErrorReport.record("AA705 Settings browser source="+browser.packageName)
                    CarSearch.page(listOf(bassItem705()),page,pageSize)''','''                    PolarisErrorReport.record("AA710 Settings source="+browser.packageName+" maxActions="+browser.maxCommandsForMediaItems)
                    CarSearch.page(listOf(bassRoot710()),page,pageSize)''')
s=one(s,'                Polaris613Nav.HOME -> polaris613Home(session)','''                BassChoice710.ROOT -> {
                    val actions=browser.maxCommandsForMediaItems>0
                    PolarisErrorReport.record("AA710 four choices source="+browser.packageName+" maxActions="+browser.maxCommandsForMediaItems+" mode="+if(actions)"browse-action" else "legacy-play")
                    CarSearch.page(BassChoice710.levels.map { bassChoice710(it,actions) },page,pageSize)
                }
                BassChoice710.option(com.dd3boh.outertune.polaris.RadioBass702.Level.OFF),
                BassChoice710.option(com.dd3boh.outertune.polaris.RadioBass702.Level.WEAK),
                BassChoice710.option(com.dd3boh.outertune.polaris.RadioBass702.Level.MEDIUM),
                BassChoice710.option(com.dd3boh.outertune.polaris.RadioBass702.Level.STRONG) -> {
                    // Browsing itself never modifies settings. If a host uses
                    // row navigation instead of the action button, show an
                    // explicit apply action; only the compatibility path plays.
                    val level=requireNotNull(BassChoice710.fromOption(parentId))
                    PolarisErrorReport.record("AA710 choice detail="+level.name)
                    CarSearch.page(listOf(bassChoice710(level,false,true)),page,pageSize)
                }
                Polaris613Nav.HOME -> polaris613Home(session)''')
s=one(s,'    private fun bassItem705():MediaItem {','''    private fun bassRoot710():MediaItem {
        val current=com.dd3boh.outertune.polaris.RadioBass702.read(context)
        return MediaItem.Builder().setMediaId(BassChoice710.ROOT)
            .setMediaMetadata(MediaMetadata.Builder().setTitle("라디오 저음줄임")
                .setSubtitle(current.label).setArtworkUri(drawableUri(R.drawable.auto_settings))
                .setIsBrowsable(true).setIsPlayable(false)
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
    }
    private fun bassChoice710(level:com.dd3boh.outertune.polaris.RadioBass702.Level,actions:Boolean,detail:Boolean=false):MediaItem {
        val selected=com.dd3boh.outertune.polaris.RadioBass702.read(context)==level
        val icon=if(selected)R.drawable.polaris710_radio_on else R.drawable.polaris710_radio_off
        val name=(if(selected)"◉ " else "○ ")+level.label
        val metadata=MediaMetadata.Builder()
            .setTitle(if(detail)"적용: "+name else name)
            .setSubtitle(if(detail)"호환 선택 · 재생 화면으로 이동할 수 있음" else if(selected)"선택됨" else null)
            .setArtworkUri(drawableUri(icon))
            .setIsBrowsable(actions&&!detail)
            .setIsPlayable(!actions||detail)
            .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM))
        if(actions&&!detail)metadata.setSupportedCommands(listOf(BassChoice710.command(level,selected)))
        return MediaItem.Builder().setMediaId(if(detail)BassChoice710.apply(level) else BassChoice710.option(level))
            .setMediaMetadata(metadata.build()).build()
    }
    private fun refreshBass710(library:MediaLibrarySession) {
        library.notifyChildrenChanged(AaRoutes705.SETTINGS,1,null)
        library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,1,null)
        library.notifyChildrenChanged(BassChoice710.ROOT,4,null)
        BassChoice710.levels.forEach { library.notifyChildrenChanged(BassChoice710.option(it),1,null) }
    }

    private fun bassItem705():MediaItem {''')
s=one(s,'        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(bassItem705(),null)','''        if(mediaId==BassChoice710.ROOT)return@future LibraryResult.ofItem(bassRoot710(),null)
        BassChoice710.choice(mediaId)?.let { level ->
            return@future LibraryResult.ofItem(bassChoice710(level,browser.maxCommandsForMediaItems>0,BassChoice710.fromApply(mediaId)!=null),null)
        }
        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(bassItem705(),null)''')
# No player or queue mutation for any bass item. The host may still switch to
# its player on the explicitly labelled legacy transport fallback.
s=one(s,'        if(request?.mediaId==AaRoutes705.BASS) {','''        val level710=request?.mediaId?.let{BassChoice710.choice(it)}
        if(level710!=null){
            com.dd3boh.outertune.polaris.RadioBass702.set(context,level710)
            PolarisErrorReport.record("AA710 selected="+level710.name+" via=legacy-transport source="+controller.packageName)
            (mediaSession as? MediaLibrarySession)?.let{refreshBass710(it)}
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Bass selected; no media to load"))
        }
        if(request?.mediaId==BassChoice710.ROOT)
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Settings folder is not playable"))
        if(request?.mediaId==AaRoutes705.BASS) {''')
# Record host support at connect, not just at the new page.
s=one(s,'        val connectionResult = super.onConnect(session, controller)','''        val connectionResult = super.onConnect(session, controller)
        PolarisErrorReport.record("AA710 connect source="+controller.packageName+" maxActions="+controller.maxCommandsForMediaItems)''')
p.write_text(s)
t=root/"app/src/test/java/com/dd3boh/outertune/playback/BassChoice710Test.kt"
t.write_text('''package com.dd3boh.outertune.playback

import org.junit.Test
import org.junit.Assert.*

class BassChoice710Test {
    @Test fun distinctExplicitLevelsAndActions() {
        assertEquals(4,BassChoice710.levels.size)
        assertEquals(8,BassChoice710.commands.toSet().size)
        for(level in BassChoice710.levels) {
            assertEquals(level,BassChoice710.fromOption(BassChoice710.option(level)))
            assertEquals(level,BassChoice710.fromApply(BassChoice710.apply(level)))
            for(selected in listOf(false,true)) {
                val command=BassChoice710.command(level,selected)
                assertEquals(level,BassChoice710.fromCommand(command))
                assertTrue(BassChoice710.accepts(command,BassChoice710.option(level)))
                assertFalse(BassChoice710.accepts(command,BassChoice710.ROOT))
                for(other in BassChoice710.levels.filter{it!=level})
                    assertFalse(BassChoice710.accepts(command,BassChoice710.option(other)))
            }
        }
        assertNull(BassChoice710.choice(BassChoice710.ROOT))
        assertNull(BassChoice710.fromCommand("unknown"))
    }
}
''')
assert 'CarSearch.page(BassChoice710.levels.map' in s
assert 'via=custom-action' in s
assert 'via=legacy-transport' in s
assert 'setSupportedCommands(listOf(BassChoice710.command' in s
print("PASS 7.10: four settings rows, independent level commands, host action-capability diagnostics, explicit legacy fallback; no CAL gear or VPN changes")
