#!/usr/bin/env python3
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def edit(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(str(p),a[:90],s.count(a))
    p.write_text(s.replace(a,b,1))
def span(p,a,b,new):
    s=p.read_text(); i=s.index(a); j=s.index(b,i)
    p.write_text(s[:i]+new+s[j:])
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100716","versionCode = 100717")
edit(g,'versionName = "7.16"','versionName = "7.17"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text(); t=s.replace("Polaris 7.16","Polaris 7.17")
    if t!=s:p.write_text(t)
# Independent five-band processor. No automatic gain, zero bands omitted, state per channel.
(host/"playback/PolarisEq717.kt").write_text('''package com.dd3boh.outertune.playback

import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.BaseAudioProcessor
import java.nio.ByteBuffer
import kotlin.math.*

class PolarisEq717: BaseAudioProcessor() {
    data class Settings(val enabled:Boolean,val gainsDb:List<Float>,val profile:String="music"){
        init { require(gainsDb.size==5 && gainsDb.all{it.isFinite() && it in -6f..6f}) }
        val isFlat get()=!enabled || gainsDb.all{it==0f}
        companion object { val OFF=Settings(false,List(5){0f}) }
    }
    @Volatile var settings=Settings.OFF
    private var built:Settings?=null
    private var rate=0
    private var channels=0
    private var stages=emptyArray<Stage>()
    private class Stage(val b0:Double,val b1:Double,val b2:Double,val a1:Double,val a2:Double,n:Int){
        private val z1=DoubleArray(n)
        private val z2=DoubleArray(n)
        fun run(x:Double,c:Int):Double {
            val y=b0*x+z1[c]
            z1[c]=b1*x-a1*y+z2[c]
            z2[c]=b2*x-a2*y
            return y
        }
        fun clear(){z1.fill(0.0);z2.fill(0.0)}
    }
    override fun onConfigure(f:AudioProcessor.AudioFormat):AudioProcessor.AudioFormat =
        if(f.encoding==C.ENCODING_PCM_16BIT || f.encoding==C.ENCODING_PCM_FLOAT)f else AudioProcessor.AudioFormat.NOT_SET
    private fun rebuild(s:Settings,r:Int,c:Int){
        stages=if(s.isFlat)emptyArray() else BANDS.zip(s.gainsDb).filter{(hz,db)->db!=0f && hz<r*0.45}.map{(hz,db)->
            val a=10.0.pow(db/40.0)
            val w=2*PI*hz/r
            val alpha=sin(w)/(2*Q)
            val d=1+alpha/a
            val b=-2*cos(w)/d
            Stage((1+alpha*a)/d,b,(1-alpha*a)/d,b,(1-alpha/a)/d,c)
        }.toTypedArray()
        built=s;rate=r;channels=c
    }
    override fun queueInput(inputBuffer:ByteBuffer){
        if(!inputBuffer.hasRemaining())return
        val s=settings
        val f=inputAudioFormat
        if(s!=built || rate!=f.sampleRate || channels!=f.channelCount)rebuild(s,f.sampleRate,f.channelCount)
        val out=replaceOutputBuffer(inputBuffer.remaining())
        if(stages.isEmpty()){out.put(inputBuffer);out.flip();return}
        var c=0
        if(f.encoding==C.ENCODING_PCM_16BIT){
            while(inputBuffer.remaining()>=2){
                var x=inputBuffer.short.toDouble()/32768.0
                for(stage in stages)x=stage.run(x,c)
                out.putShort((x*32768.0).roundToInt().coerceIn(-32768,32767).toShort())
                c=(c+1)%channels
            }
        }else{
            while(inputBuffer.remaining()>=4){
                var x=inputBuffer.float.toDouble()
                for(stage in stages)x=stage.run(x,c)
                out.putFloat(x.coerceIn(-1.0,1.0).toFloat())
                c=(c+1)%channels
            }
        }
        inputBuffer.position(inputBuffer.limit())
        out.flip()
    }
    override fun onFlush(){stages.forEach{it.clear()};built=null}
    override fun onReset(){stages=emptyArray();built=null;rate=0;channels=0}
    companion object{
        val BANDS=listOf(50.0,175.0,550.0,1750.0,5500.0)
        const val Q=1.4
        const val MAX_DB=6f
    }
}
''')
(host/"polaris/RadioBass702.kt").write_text('''package com.dd3boh.outertune.polaris

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import com.dd3boh.outertune.playback.PolarisEq717

object RadioBass702 {
    enum class Level(val label:String){
        OFF("OFF"),ON("ON");
        fun next()=if(this==OFF)ON else OFF
    }
    val changes=MutableStateFlow(0L)
    private fun prefs(ctx:Context)=ctx.getSharedPreferences("polaris_radio_bass_702",Context.MODE_PRIVATE)
    fun read(ctx:Context)=if(prefs(ctx).getString("level","OFF") in setOf("ON","WEAK","MEDIUM","STRONG"))Level.ON else Level.OFF
    fun set(ctx:Context,level:Level):Level {
        if(read(ctx)!=level){
            prefs(ctx).edit().putString("level",level.name).apply()
            changes.value++
        }
        return level
    }
    fun cycle(ctx:Context):Level=set(ctx,read(ctx).next())
    fun gains(ctx:Context,radio:Boolean):List<Float>{
        val fallback=if(radio)listOf(-4f,-3f,-1f,0f,0f) else List(5){0f}
        val v=prefs(ctx).getString(if(radio)"radio717" else "music717",null)
            ?.split(',')?.mapNotNull{it.toFloatOrNull()?.takeIf{n->n.isFinite() && n in -6f..6f}}
        return v?.takeIf{it.size==5}?:fallback
    }
    fun save(ctx:Context,radio:Boolean,gains:List<Float>){
        require(gains.size==5 && gains.all{it.isFinite() && it in -6f..6f})
        prefs(ctx).edit().putString(if(radio)"radio717" else "music717",gains.joinToString(",")).apply()
        changes.value++
    }
    fun musicEnabled(ctx:Context)=prefs(ctx).getBoolean("musicEnabled717",false)
    fun musicEnabled(ctx:Context,enabled:Boolean){
        prefs(ctx).edit().putBoolean("musicEnabled717",enabled).apply()
        changes.value++
    }
    fun select(ctx:Context,isRadio:Boolean)=PolarisEq717.Settings(
        if(isRadio)read(ctx)==Level.ON else musicEnabled(ctx),gains(ctx,isRadio),
        if(isRadio)"radio" else "music")
}
''')
# Explicit profiles UI; no legacy presets or headphone curves.
(host/"ui/screens/settings/EqualizerSettings.kt").write_text('''package com.dd3boh.outertune.ui.screens.settings

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Equalizer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.navigation.NavController
import com.dd3boh.outertune.polaris.RadioBass702
import com.dd3boh.outertune.ui.component.ColumnWithContentPadding
import com.dd3boh.outertune.ui.component.FloatingTopBar
import com.dd3boh.outertune.ui.component.PreferenceEntry
import com.dd3boh.outertune.ui.component.EqualizerGraph

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EqualizerSettings(navController:NavController,scrollBehavior:TopAppBarScrollBehavior){
    val ctx=LocalContext.current
    val revision by RadioBass702.changes.collectAsState()
    var radio by remember{mutableStateOf(false)}
    val gains=remember(revision,radio){RadioBass702.gains(ctx,radio)}
    val enabled=remember(revision,radio){if(radio)RadioBass702.read(ctx)==RadioBass702.Level.ON else RadioBass702.musicEnabled(ctx)}
    ColumnWithContentPadding(modifier=Modifier.fillMaxHeight(),columnModifier=Modifier.padding(horizontal=16.dp)){
        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
            FilterChip(selected=!radio,onClick={radio=false},label={Text("스트리밍")})
            FilterChip(selected=radio,onClick={radio=true},label={Text("라디오 저음줄임")})
        }
        ElevatedCard(modifier=Modifier.fillMaxWidth()){
            Row(Modifier.fillMaxWidth().padding(16.dp),verticalAlignment=Alignment.CenterVertically){
                Text(if(radio)"저음줄임" else "음악 EQ",modifier=Modifier.weight(1f))
                Switch(checked=enabled,onCheckedChange={
                    if(radio)RadioBass702.set(ctx,if(it)RadioBass702.Level.ON else RadioBass702.Level.OFF)
                    else RadioBass702.musicEnabled(ctx,it)
                })
            }
            EqualizerGraph(gainsDb=gains,enabled=true,onBand={i,db->
                RadioBass702.save(ctx,radio,RadioBass702.gains(ctx,radio).toMutableList().also{it[i]=db})
            },modifier=Modifier.fillMaxWidth().padding(12.dp))
            TextButton(onClick={RadioBass702.save(ctx,radio,List(5){0f})},modifier=Modifier.align(Alignment.End)){
                Text("초기화")
            }
        }
        Text("50 · 175 · 550 · 1750 · 5500 Hz / ±6 dB",Modifier.padding(top=12.dp))
        Text("자동 음량 감쇠 없음 · 증폭 시 클리핑 가능",Modifier.padding(top=8.dp))
    }
    FloatingTopBar(title="Polaris EQ",navController=navController)
}

@Composable
fun EqualizerEntry(navController:NavController){
    PreferenceEntry(title={Text("Polaris EQ")},description="스트리밍 · 라디오 독립 프로필",
        icon={Icon(Icons.Rounded.Equalizer,null)},onClick={navController.navigate("settings/player/equalizer")})
}
''')
p=host/"ui/component/EqualizerGraph.kt"
s=p.read_text().replace("EqualizerAudioProcessor","PolarisEq717").replace("(maxDb - t * 2 * maxDb).roundToInt().toFloat()","((maxDb - t * 2 * maxDb)*2).roundToInt()/2f")
s=s.replace('(2 * maxDb).toInt() - 1','(4 * maxDb).toInt() - 1').replace('target.roundToInt().toFloat().coerceIn(-maxDb, maxDb)','((target*2).roundToInt()/2f).coerceIn(-maxDb,maxDb)')
s=s.replace('if (hz >= 1000) "${(hz / 1000).roundToInt()}k" else "${hz.roundToInt()}"','if (hz >= 1000) (hz / 1000).toString()+"k" else hz.roundToInt().toString()')
s=s.replace('if (hz >= 1000) "${(hz / 1000).roundToInt()} kHz" else "${hz.roundToInt()} Hz"','hz.roundToInt().toString()+" Hz"')
s=s.replace('db.roundToInt().let { if (it > 0) "+$it" else "$it" }','(if(db>0) "+" else "")+db.toString()')
p.write_text(s)
p=host/"playback/MusicService.kt"
edit(p,"val equalizerProcessor = EqualizerAudioProcessor()\n    private var musicEq702=EqualizerAudioProcessor.Settings.OFF","val equalizerProcessor = PolarisEq717()")
edit(p,"com.dd3boh.outertune.polaris.RadioBass702.select(radio,com.dd3boh.outertune.polaris.RadioBass702.read(this),musicEq702)","com.dd3boh.outertune.polaris.RadioBass702.select(this,radio)")
span(p,"            // Read once a buffer as well: a band is heard moving as its slider moves.","            // Both read by the renderer once a buffer","")
edit(p,"val playerVolume = MutableStateFlow(dataStore.get(PlayerVolumeKey, 1f).coerceIn(0f, 1f))","val playerVolume = MutableStateFlow(1f)")
span(p,"            combine(\n                // Saver holds the volume","            dataStore.data\n                .map { it[SkipSilenceKey]",'''            combine(sleepTimer.fadeFactor,proximityVolume.factor,transitionFade.factor){a,b,c->a*b*c}
                .collectLatest(scope){volume->
                    gainProcessor.gain=1f
                    withContext(Dispatchers.Main){exoPlayer.volume=volume}
                }

''')
span(p,"            combine(\n                currentFormat,\n                dataStore.data\n                    .map { it[AudioNormalizationKey]","            // network connectivity","")
edit(p,"        val volume = playerVolume.value\n        lastingScope.launch { dataStore.edit { it[PlayerVolumeKey] = volume } }","")
span(p,"                com.dd3boh.outertune.polaris.RadioBass702.Level.WEAK->","            }\n            val fmLayout707",'''                com.dd3boh.outertune.polaris.RadioBass702.Level.ON->R.drawable.polaris714_bass_2
''')
# AA background: one bounded bootstrap per connection epoch, no activity or forced play.
edit(p,"    internal fun carController705(controller:",'''    private var aaInit717=false
    internal fun initAa717(){
        if(aaInit717)return
        aaInit717=true
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA717 background init")
        runCatching{com.dd3boh.outertune.utils.Throttle.onNetworkChanged()}
        runCatching{com.dd3boh.outertune.utils.NetworkPace.forget()}
        runCatching{com.dd3boh.outertune.utils.YouTubeTrouble.networkChanged()}
        runCatching{YouTube.forgetIdleConnections()}
        runCatching{playerStreamClient.connectionPool.evictAll()}
    }
    internal fun carController705(controller:''')
edit(p,"if(connected)aaControllers705.add(controller) else aaControllers705.remove(controller)","if(connected)aaControllers705.add(controller) else {aaControllers705.remove(controller);if(aaControllers705.isEmpty())aaInit717=false}")
# menu and notifications now have two profile states.
p=host/"playback/BassChoice710.kt"
edit(p,"listOf(Level.OFF,Level.WEAK,Level.MEDIUM,Level.STRONG)","listOf(Level.OFF,Level.ON)")
p=host/"playback/AutoCar.kt"
span(p,"    private val levels=listOf(\n        com.dd3boh.outertune.polaris.RadioBass702.Level.OFF,","    @Suppress(\"DEPRECATION\")","    private val levels=com.dd3boh.outertune.polaris.RadioBass702.Level.entries.toList()\n")
p=host/"playback/MediaLibrarySessionCallback.kt"
edit(p,'            service.ensureUpdateVpn711("AA connected")','            service.initAa717()\n            service.ensureUpdateVpn711("AA connected")')
span(p,"                // The old loop retried the same failing endpoint indefinitely.","            }\n        }\n    }\n\n    override fun onCustomCommand",'''                // The account endpoint failing with a healthy route is not evidence of a VPN failure.
                if(!route.catalogReady709.value && route.healthy.value)
                    PolarisErrorReport.record("AA717 account catalogue unavailable; no forced VPN reconnect")
''')
for p in [host/"playback/MediaLibrarySessionCallback.kt",host/"playback/MusicService.kt"]:
    s=p.read_text()
    for name in ["AaRoutes705.SETTINGS","AaRoutes705.SETTINGS_715","AaRoutes705.LEGACY_SETTINGS"]:
        s=s.replace("notifyChildrenChanged("+name+",5,null)","notifyChildrenChanged("+name+",3,null)")
    for name in ["BassChoice710.ROOT","AaRoutes705.BASS"]:
        s=s.replace("notifyChildrenChanged("+name+",4,null)","notifyChildrenChanged("+name+",2,null)")
    p.write_text(s)
p=root/"app/src/main/java/app/polaris/dualaccount/DualCarCatalog.kt"
edit(p,'catch(e:Exception){logFailure(e.javaClass.simpleName);null}','''catch(e:Exception){
            val reason=when(e){
                is io.ktor.client.plugins.ResponseException->"HTTP "+e.response.status.value
                is java.net.UnknownHostException->"DNS"
                is java.io.IOException->"IO "+e.javaClass.simpleName
                is IllegalStateException->if(e.message=="identity mismatch")"identity mismatch" else "state"
                else->e.javaClass.simpleName
            }
            logFailure(reason);null
        }''')
# Remove normalization controls, legacy volume slider and misleading diagnostic toggle.
p=host/"ui/screens/settings/fragments/PlayerFrag.kt"
span(p,"    val (audioNormalization, onAudioNormalizationChange)","    SwitchPreference(\n        modifier = Modifier.settingRow(R.string.skip_silence)","")
edit(p,"    LoudnessRepairEntry()\n}","}")
p=host/"ui/menu/PlayerMenu.kt"
span(p,"    Row(\n        horizontalArrangement = Arrangement.spacedBy(24.dp),\n        verticalAlignment = Alignment.CenterVertically,\n        modifier = Modifier\n            .fillMaxWidth()\n            .padding(horizontal = 24.dp)\n            .padding(top = 24.dp, bottom = 6.dp)","    GridMenu(\n","")
p=host/"ui/dialog/SignalPathDialog.kt"
edit(p,"    val (normalizing) = rememberPreference(AudioNormalizationKey, true)","    val normalizing = false")
edit(p,"    val (equalizerOn) = rememberPreference(EqualizerEnabledKey, false)","    val equalizerOn = !playerConnection.service.equalizerProcessor.settings.isFlat")
# Tests reflect the new two-state model; do not assert old 10-band semantics for new processor.
test=root/"app/src/test/java/com/dd3boh/outertune"
p=test/"playback/BassChoice710Test.kt"
edit(p,"assertEquals(4,BassChoice710.levels.size)","assertEquals(2,BassChoice710.levels.size)")
edit(p,"assertEquals(8,BassChoice710.commands.toSet().size)","assertEquals(4,BassChoice710.commands.toSet().size)")
(test/"polaris/RadioBass702Test.kt").write_text('''package com.dd3boh.outertune.polaris
import org.junit.Test
import org.junit.Assert.*
import com.dd3boh.outertune.playback.PolarisEq717
class RadioBass702Test {
    @Test fun cycleAndSettings(){
        assertEquals(RadioBass702.Level.ON,RadioBass702.Level.OFF.next())
        assertEquals(RadioBass702.Level.OFF,RadioBass702.Level.ON.next())
        assertEquals(listOf(50.0,175.0,550.0,1750.0,5500.0),PolarisEq717.BANDS)
        assertTrue(PolarisEq717.Settings.OFF.isFlat)
        assertTrue(PolarisEq717.Settings(true,List(5){0f}).isFlat)
        assertFalse(PolarisEq717.Settings(true,listOf(3f,0f,0f,0f,0f)).isFlat)
        assertFalse(PolarisEq717.Settings(true,listOf(-3f,0f,0f,0f,0f)).isFlat)
    }
}
''')
(test/"playback/PolarisEq717Test.kt").write_text('''package com.dd3boh.outertune.playback
import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.*
import org.junit.Assert.*
import org.junit.Test
class PolarisEq717Test {
    private val rate=48000
    private fun measure(gains:List<Float>,hz:Double):Double{
        val p=PolarisEq717().apply{
            settings=PolarisEq717.Settings(true,gains)
            configure(AudioProcessor.AudioFormat(rate,2,C.ENCODING_PCM_FLOAT))
            flush()
        }
        var si=0.0;var so=0.0
        for(at in 0 until rate step 1000){
            val b=ByteBuffer.allocateDirect(8000).order(ByteOrder.nativeOrder())
            for(i in 0 until 1000){
                val x=(0.1*sin(2*PI*hz*(at+i)/rate)).toFloat()
                b.putFloat(x);b.putFloat(x)
            }
            b.flip();p.queueInput(b);val o=p.output
            for(i in 0 until 1000){
                val y=o.float.toDouble();val right=o.float.toDouble()
                assertEquals(y,right,0.00001)
                if(at>=rate/2){
                    val x=0.1*sin(2*PI*hz*(at+i)/rate)
                    si+=x*x;so+=y*y
                }
            }
        }
        return 10*log10(so/si)
    }
    @Test fun gainMatchesRequestedWithoutGlobalAttenuation(){
        for((i,hz) in PolarisEq717.BANDS.withIndex()){
            for(db in listOf(-6f,6f)){
                val g=List(5){if(it==i)db else 0f}
                assertEquals(db.toDouble(),measure(g,hz),0.12)
                assertEquals(0.0,measure(g,if(hz<1000)10000.0 else 50.0),0.12)
            }
        }
    }
    @Test fun offPreservesPcm(){
        val p=PolarisEq717().apply{
            settings=PolarisEq717.Settings.OFF
            configure(AudioProcessor.AudioFormat(rate,2,C.ENCODING_PCM_16BIT));flush()
        }
        val bytes=ByteArray(4000){(it*37).toByte()}
        val b=ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder()).put(bytes)
        b.flip();p.queueInput(b)
        assertArrayEquals(bytes,ByteArray(bytes.size).also{p.output.get(it)})
    }
}
''')
print("PASS 7.17 integration anchors: independent EQ, two profiles, AA bootstrap, unity gain")
