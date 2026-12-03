#!/usr/bin/env python3
"""7.04: AA playback mode + two account hearts; CAL Settings screen repair."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:180],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):
    p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100703","versionCode = 100704")
edit(g,'versionName = "7.03"','versionName = "7.04"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.03","Polaris 7.04")
    if t!=s:p.write_text(t)

# A single driver-facing command, four mutually exclusive states.
mode=host/"playback/CarPlaybackMode704.kt"
mode.write_text('''package com.dd3boh.outertune.playback

import androidx.media3.common.Player

internal enum class CarPlaybackMode704(val shuffle: Boolean, val repeat: Int, val label: String) {
    ORDERED(false, Player.REPEAT_MODE_OFF, "Sequential"),
    RANDOM(true, Player.REPEAT_MODE_OFF, "Shuffle"),
    LOOP(false, Player.REPEAT_MODE_ALL, "Repeat all"),
    ONE(false, Player.REPEAT_MODE_ONE, "Repeat one");
    fun next() = entries[(ordinal + 1) % entries.size]
    companion object {
        const val COMMAND = "POLARIS_PLAY_MODE_704"
        fun read(shuffle: Boolean, repeat: Int) = when {
            repeat == Player.REPEAT_MODE_ONE -> ONE
            shuffle -> RANDOM
            repeat == Player.REPEAT_MODE_ALL -> LOOP
            else -> ORDERED
        }
    }
}
''')
test=root/"app/src/test/java/com/dd3boh/outertune/playback/CarPlaybackMode704Test.kt"
test.parent.mkdir(parents=True,exist_ok=True)
test.write_text('''package com.dd3boh.outertune.playback

import androidx.media3.common.Player
import org.junit.Test
import org.junit.Assert.*

class CarPlaybackMode704Test {
    @Test fun cyclesAndNormalizes() {
        val modes=CarPlaybackMode704.entries
        modes.forEachIndexed { i, mode ->
            assertEquals(modes[(i+1)%4], mode.next())
            assertEquals(mode, CarPlaybackMode704.read(mode.shuffle, mode.repeat))
            assertFalse(mode.shuffle && mode.repeat != Player.REPEAT_MODE_OFF)
        }
        assertEquals(CarPlaybackMode704.ONE, CarPlaybackMode704.read(true, Player.REPEAT_MODE_ONE))
    }
}
''')
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'                .add(SessionCommand("POLARIS_LIKE_P_702", Bundle.EMPTY))','''                .add(SessionCommand("POLARIS_LIKE_P_702", Bundle.EMPTY))
                .add(SessionCommand(CarPlaybackMode704.COMMAND, Bundle.EMPTY))''')
s=one(s,'        if(customCommand.customAction in setOf("POLARIS_LIKE_R_702","POLARIS_LIKE_P_702")) return scope.future {','''        if(customCommand.customAction == CarPlaybackMode704.COMMAND) {
            val player=session.player
            val next=CarPlaybackMode704.read(player.shuffleModeEnabled,player.repeatMode).next()
            player.repeatMode=next.repeat
            player.shuffleModeEnabled=next.shuffle
            service.updateNotification()
            Log.i("PolarisAA704","Playback mode="+next.name)
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
        }
        if(customCommand.customAction in setOf("POLARIS_LIKE_R_702","POLARIS_LIKE_P_702")) return scope.future {''')
p.write_text(s)
p=host/"playback/MusicService.kt"
s=p.read_text()
s=one(s,'    private var likesJob702:Job?=null','''    private var calSessions704=0
    private val carActive704 get()=inCar||calSessions704>0
    internal fun attachCal704(){
        calSessions704++
        if(::mediaSession.isInitialized){updateNotification();refreshLikes702()}
        android.util.Log.i("PolarisAA704","CAL attached count="+calSessions704)
    }
    internal fun detachCal704(){
        calSessions704=(calSessions704-1).coerceAtLeast(0)
        if(::mediaSession.isInitialized)updateNotification()
    }
    private var likesJob702:Job?=null''')
s=one(s,'if(!inCar||android.os.Build.VERSION.SDK_INT<28||likesJob702?.isActive==true)return','if(!carActive704||android.os.Build.VERSION.SDK_INT<28||likesJob702?.isActive==true)return')
s=one(s,'val buttons = if (inCar) MediaControlButtons.CAR else MediaControlButtons.layout(mediaControlButtons)','val buttons = if (carActive704) MediaControlButtons.CAR else MediaControlButtons.layout(mediaControlButtons)')
s=one(s,'if(inCar&&android.os.Build.VERSION.SDK_INT>=28&&!isRadio&&item!=null){','if(carActive704&&android.os.Build.VERSION.SDK_INT>=28&&!isRadio&&item!=null){')
s=one(s,'''                if(button!=MediaControlButton.LIKE)listOf(mediaControlButton(button))
                else app.polaris.dualaccount.Slot.entries.map{slot->''','''                if(button==MediaControlButton.REPEAT)emptyList()
                else if(button==MediaControlButton.SHUFFLE){
                    val mode=CarPlaybackMode704.read(activePlayer.shuffleModeEnabled,activePlayer.repeatMode)
                    val icon=when(mode){
                        CarPlaybackMode704.ORDERED->CommandButton.ICON_SHUFFLE_OFF
                        CarPlaybackMode704.RANDOM->CommandButton.ICON_SHUFFLE_ON
                        CarPlaybackMode704.LOOP->CommandButton.ICON_REPEAT_ALL
                        CarPlaybackMode704.ONE->CommandButton.ICON_REPEAT_ONE
                    }
                    listOf(CommandButton.Builder(icon).setDisplayName(mode.label)
                        .setSessionCommand(androidx.media3.session.SessionCommand(CarPlaybackMode704.COMMAND,android.os.Bundle.EMPTY)).build())
                }
                else if(button!=MediaControlButton.LIKE)listOf(mediaControlButton(button))
                else app.polaris.dualaccount.Slot.entries.map{slot->''')
# Never hide an account action during snapshot loading. toggle() validates
# the account identity and a complete snapshot before any remote mutation.
s=one(s,'.setEnabled(state!=null).build()','.setEnabled(true).build()')
s=one(s,'            mediaSession.setCustomLayout(layout)','''            android.util.Log.d("PolarisAA704","AA layout commands="+layout.map{it.sessionCommand?.customAction})
            mediaSession.setCustomLayout(layout)''')
p.write_text(s)
p=host/"playback/AutoCar.kt"
s=p.read_text()
s=one(s,'    private fun connect() {\n        val main = ContextCompat.getMainExecutor(carContext)','''    private fun connect() {
        var attachedService704: MusicService? = null
        val main = ContextCompat.getMainExecutor(carContext)''')
s=one(s,'                        .registerMediaPlaybackToken(MediaSessionCompat.Token.fromToken(service.platformToken))','''                        .registerMediaPlaybackToken(MediaSessionCompat.Token.fromToken(service.platformToken))
                    if(lifecycle.currentState!=androidx.lifecycle.Lifecycle.State.DESTROYED && attachedService704==null){
                        attachedService704=service
                        service.attachCal704()
                    }''')
s=one(s,'            override fun onDestroy(owner: LifecycleOwner) = MediaController.releaseFuture(browser)','''            override fun onDestroy(owner: LifecycleOwner) {
                attachedService704?.detachCal704()
                attachedService704=null
                MediaController.releaseFuture(browser)
            }''')
s=one(s,'''        screenManager.push(RadioSettings702Screen(carContext))
        return''','''        Log.i("PolarisAA704","Opening Settings via CAL")
        screenManager.push(RadioSettings702Screen(carContext))
        return''')
s=one(s,'''    override fun onGetTemplate():Template {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(carContext)
        val row=Row.Builder().setTitle("라디오 저음줄임").addText(level.label)
            .setOnClickListener{
                com.dd3boh.outertune.polaris.RadioBass702.cycle(carContext)
                invalidate()
            }.build()
        return ListTemplate.Builder().setHeader(Header.Builder().setTitle("Settings").setStartHeaderAction(Action.BACK).build())
            .setSingleList(ItemList.Builder().addItem(row).build()).build()
    }''','''    override fun onGetTemplate():Template = safely {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(carContext)
        Log.i("PolarisAA704","Settings render level="+level.name)
        val row=Row.Builder().setTitle("라디오 저음줄임").addText(level.label)
            .setImage(carContext.icon(R.drawable.auto_settings),Row.IMAGE_TYPE_ICON)
            .setOnClickListener{
                val next=com.dd3boh.outertune.polaris.RadioBass702.cycle(carContext)
                Log.i("PolarisAA704","Radio bass="+next.name)
                invalidate()
            }.build()
        SectionedItemTemplate.Builder()
            .setHeader(Header.Builder().setTitle("Settings").setStartHeaderAction(Action.BACK).build())
            .setScrollStatePersistenceStrategy(SectionedItemTemplate.SCROLL_STATE_PRESERVE_INDEX)
            .addSection(RowSection.Builder().addItem(row).build()).build()
    }''')
p.write_text(s)
assert "CarPlaybackMode704.COMMAND" in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert "MediaControlButton.REPEAT)emptyList()" in (host/"playback/MusicService.kt").read_text()
assert "Settings render level=" in (host/"playback/AutoCar.kt").read_text()
print("PASS 7.04 source gates: AA four-state mode, two independent heart actions, CAL connection and Settings row section")
