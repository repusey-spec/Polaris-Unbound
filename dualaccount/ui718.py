#!/usr/bin/env python3
from pathlib import Path
import sys
root=Path(sys.argv[1])
h=root/"app/src/main/java/com/dd3boh/outertune"
def edit(p,a,b):
    s=p.read_text();assert s.count(a)==1,(str(p),a[:100],s.count(a));p.write_text(s.replace(a,b,1))
def span(p,a,b,new):
    s=p.read_text();i=s.index(a);j=s.index(b,i);p.write_text(s[:i]+new+s[j:])
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100717","versionCode = 100718")
edit(g,'versionName = "7.17"','versionName = "7.18"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.17","Polaris 7.18")
    if s!=t:p.write_text(t)
# Original lightweight sample-peak lookahead implementation, independent of the old EQ.
(h/"playback/PolarisLimiter718.kt").write_text('''package com.dd3boh.outertune.playback
import kotlin.math.*

internal class PolarisLimiter718(rate:Int,private val channels:Int){
    val delayFrames=(rate*0.005).roundToInt().coerceAtLeast(1)
    private val size=delayFrames+2
    private val ring=DoubleArray(size*channels)
    private val peaks=DoubleArray(size)
    private val indices=LongArray(size)
    private var head=0
    private var count=0
    private var written=0L
    private val ceiling=10.0.pow(-1.0/20)
    private val release=1-exp(-1.0/(rate*0.065))
    private var gain=1.0
    var maxReduction=0.0
        private set
    var limitedFrames=0L
        private set
    val reduction get()=-20*log10(gain.coerceAtLeast(1e-12))
    private val zeros=DoubleArray(channels)
    private val tail=DoubleArray(channels)
    fun push(frame:DoubleArray,out:DoubleArray):Boolean{
        val t=written++
        val earliest=t-delayFrames
        while(count>0&&indices[head]<earliest){head=(head+1)%size;count--}
        val ri=(t%size).toInt()*channels
        var peak=0.0
        for(c in 0 until channels){
            val x=frame[c].takeIf{it.isFinite()}?:0.0
            ring[ri+c]=x;peak=max(peak,abs(x))
        }
        while(count>0&&peaks[(head+count-1)%size]<=peak)count--
        val end=(head+count)%size
        peaks[end]=peak;indices[end]=t;count++
        if(earliest<0)return false
        val target=min(1.0,ceiling/max(ceiling,peaks[head]))
        gain=if(target<gain)max(target,gain-1.0/delayFrames) else min(target,gain+(1-gain)*release)
        val offset=(earliest%size).toInt()*channels
        var actual=0.0
        for(c in 0 until channels)actual=max(actual,abs(ring[offset+c]))
        // Never allow even an unforeseen transient to exceed the ceiling.
        gain=min(gain,ceiling/max(ceiling,actual))
        for(c in 0 until channels)out[c]=ring[offset+c]*gain
        if(gain<0.99999)limitedFrames++
        maxReduction=max(maxReduction,reduction)
        return true
    }
    fun drain(emit:(DoubleArray)->Unit){
        if(written==0L)return
        repeat(delayFrames){if(push(zeros,tail))emit(tail)}
    }
}
''')
p=h/"playback/PolarisEq717.kt"
edit(p,'val profile:String="music")','val profile:String="music",val limiter:Boolean=true)')
edit(p,'    private var stages=emptyArray<Stage>()','''    private var stages=emptyArray<Stage>()
    private var limiter718:PolarisLimiter718?=null
    private var frame=DoubleArray(0)
    private var limited=DoubleArray(0)
    data class Meter(val current:Double=0.0,val maximum:Double=0.0,val frames:Long=0L)
    @Volatile var meter=Meter()
        private set
    private fun publishMeter(){val l=limiter718;meter=if(l==null)Meter() else Meter(l.reduction,l.maxReduction,l.limitedFrames)}''')
edit(p,'        built=s;rate=r;channels=c','''        limiter718=if(!s.isFlat&&s.limiter)PolarisLimiter718(r,c) else null
        frame=DoubleArray(c);limited=DoubleArray(c)
        built=s;rate=r;channels=c
        publishMeter()''')
span(p,'    override fun queueInput(inputBuffer:ByteBuffer){','    companion object{','''    private fun putFrame(out:ByteBuffer,values:DoubleArray,encoding:Int){
        for(x in values){
            if(encoding==C.ENCODING_PCM_16BIT)
                out.putShort((x*32768.0).roundToInt().coerceIn(-32768,32767).toShort())
            else out.putFloat(x.coerceIn(-1.0,1.0).toFloat())
        }
    }
    override fun queueInput(inputBuffer:ByteBuffer){
        if(!inputBuffer.hasRemaining())return
        val s=settings
        val f=inputAudioFormat
        val change=s!=built || rate!=f.sampleRate || channels!=f.channelCount
        val old=limiter718
        val extra=if(change && old!=null)old.delayFrames*f.bytesPerFrame else 0
        val out=replaceOutputBuffer(inputBuffer.remaining()+extra)
        if(change){
            if(rate==f.sampleRate && channels==f.channelCount)
                old?.drain{putFrame(out,it,f.encoding)}
            rebuild(s,f.sampleRate,f.channelCount)
        }
        if(stages.isEmpty()){out.put(inputBuffer);out.flip();return}
        val lim=limiter718
        while(inputBuffer.remaining()>=f.bytesPerFrame){
            for(c in 0 until channels){
                var x=if(f.encoding==C.ENCODING_PCM_16BIT)inputBuffer.short.toDouble()/32768.0 else inputBuffer.float.toDouble()
                for(stage in stages)x=stage.run(x,c)
                frame[c]=x
            }
            if(lim==null)putFrame(out,frame,f.encoding)
            else if(lim.push(frame,limited))putFrame(out,limited,f.encoding)
        }
        inputBuffer.position(inputBuffer.limit())
        publishMeter()
        out.flip()
    }
    override fun onQueueEndOfStream(){
        val l=limiter718?:return
        val f=inputAudioFormat
        val out=replaceOutputBuffer(l.delayFrames*f.bytesPerFrame)
        l.drain{putFrame(out,it,f.encoding)}
        publishMeter();out.flip()
        limiter718=null
    }
    override fun onFlush(){stages.forEach{it.clear()};built=null;limiter718=null;meter=Meter()}
    override fun onReset(){stages=emptyArray();built=null;rate=0;channels=0;limiter718=null;meter=Meter()}
''')
p=h/"polaris/RadioBass702.kt"
edit(p,'    fun select(ctx:Context,isRadio:Boolean)=','''    fun limiter(ctx:Context)=prefs(ctx).getBoolean("limiter718",true)
    fun limiter(ctx:Context,enabled:Boolean){
        prefs(ctx).edit().putBoolean("limiter718",enabled).apply()
        changes.value++
    }
    fun select(ctx:Context,isRadio:Boolean)=''')
edit(p,'        if(isRadio)"radio" else "music")','        if(isRadio)"radio" else "music",limiter(ctx))')
p=h/"ui/screens/settings/EqualizerSettings.kt"
edit(p,'        Text("자동 음량 감쇠 없음 · 증폭 시 클리핑 가능",Modifier.padding(top=8.dp))','''        val limiter=remember(revision){RadioBass702.limiter(ctx)}
        var meter by remember{mutableStateOf(com.dd3boh.outertune.playback.PolarisEq717.Meter())}
        LaunchedEffect(Unit){
            while(true){
                meter=com.dd3boh.outertune.playback.MusicService.alive()?.equalizerProcessor?.meter
                    ?:com.dd3boh.outertune.playback.PolarisEq717.Meter()
                kotlinx.coroutines.delay(250)
            }
        }
        Row(Modifier.fillMaxWidth().padding(top=12.dp),verticalAlignment=Alignment.CenterVertically){
            Text("클리핑 방지 (Limiter)",Modifier.weight(1f))
            Switch(checked=limiter,onCheckedChange={RadioBass702.limiter(ctx,it)})
        }
        if(limiter){
            LinearProgressIndicator(progress={ (meter.current/12).toFloat().coerceIn(0f,1f) },modifier=Modifier.fillMaxWidth())
            Text("현재 감쇠 %.1f dB · 최대 %.1f dB".format(meter.current,meter.maximum))
            Text("5 ms 선행 제어 · -1 dBFS · 실제 재생 중인 프로필")
        }else Text("리미터 OFF · 증폭 시 클리핑 가능")
        Text("자동 음량 평준화 없음",Modifier.padding(top=8.dp))''')
# Notify legacy browse IDs and current Radio and Home lists on real programme changes.
p=h/"playback/MusicService.kt"
edit(p,'    private var aaInit717=false','''    private val radioProgramPrefs718 by lazy {getSharedPreferences("polaris_current_program_v3",MODE_PRIVATE)}
    private var radioNotifyJob718:Job?=null
    private fun radioChanged718(){
        if(radioNotifyJob718?.isActive==true)return
        radioNotifyJob718=scope.launch{
            delay(250)
            if(::mediaSession.isInitialized){
                for(id in listOf(RadioCatalog.RADIO_ROOT_ID,RadioCatalog.RADIO_BROWSE_ROOT_ID,
                    RadioCatalog.RADIO_BROWSE_PREVIOUS_ROOT_ID,
                    com.dd3boh.outertune.polaris.Polaris613Nav.RADIO,
                    com.dd3boh.outertune.polaris.Polaris613Nav.HOME,
                    com.dd3boh.outertune.polaris.Polaris613Nav.KR,
                    com.dd3boh.outertune.polaris.Polaris613Nav.WORLD)){
                    runCatching{mediaSession.notifyChildrenChanged(id,Int.MAX_VALUE,null)}
                }
            }
        }
    }
    private val programListener718=android.content.SharedPreferences.OnSharedPreferenceChangeListener{_,key->
        if(key?.endsWith("_program")==true||key?.endsWith("_start")==true)radioChanged718()
    }
    private var aaModeJob718:Job?=null
    private var aaReady718=false
    private var aaNetwork718:android.net.Network?=null
    @Volatile private var aaBlocked718=false
    private var aaCallback718:ConnectivityManager.NetworkCallback?=null
    internal fun aaCatalogueAllowed718()=!carActive704 || aaReady718
    private fun syncAa718(){
        if(!carActive704){
            aaModeJob718?.cancel();aaModeJob718=null
            aaReady718=false;aaNetwork718=null;aaBlocked718=false
            aaCallback718?.let{cb->runCatching{getSystemService<ConnectivityManager>()?.unregisterNetworkCallback(cb)}}
            aaCallback718=null
            return
        }
        if(aaModeJob718?.isActive==true)return
        val cm=getSystemService<ConnectivityManager>()?:return
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        fun note(msg:String)=com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA718 mode "+msg)
        val cb=object:ConnectivityManager.NetworkCallback(){
            override fun onBlockedStatusChanged(network:android.net.Network,blocked:Boolean){
                if(network==cm.activeNetwork){aaBlocked718=blocked;note("network blocked="+blocked)}
            }
            override fun onLost(network:android.net.Network){
                if(network==aaNetwork718)scope.launch{aaReady718=false;aaNetwork718=null}
            }
        }
        aaCallback718=cb
        runCatching{cm.registerDefaultNetworkCallback(cb)}.onFailure{note("callback "+it.javaClass.simpleName)}
        aaModeJob718=scope.launch{
            note("entered")
            var lastAttempt=0L
            while(carActive704){
                val net=cm.activeNetwork
                if(net!=aaNetwork718){
                    aaReady718=false;aaNetwork718=net;lastAttempt=0L
                    note("network changed")
                }
                if(net==null||aaBlocked718||!route.healthy.value){
                    aaReady718=false
                }else if(!aaReady718){
                    // Allow the established route and account client to settle together.
                    delay(1000)
                    if(carActive704&&cm.activeNetwork==net&&!aaBlocked718&&route.healthy.value){
                        runCatching{com.dd3boh.outertune.utils.Throttle.onNetworkChanged()}
                        runCatching{com.dd3boh.outertune.utils.NetworkPace.forget()}
                        runCatching{com.dd3boh.outertune.utils.YouTubeTrouble.networkChanged()}
                        runCatching{YouTube.forgetIdleConnections()}
                        runCatching{playerStreamClient.connectionPool.evictAll()}
                        aaReady718=true
                        lastAttempt=android.os.SystemClock.elapsedRealtime()
                        note("route ready foreground="+foregroundNow())
                        if(::mediaSession.isInitialized)mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"AA718 session ready",true)
                    }
                }else if(!route.catalogReady709.value&&android.os.SystemClock.elapsedRealtime()-lastAttempt>=20_000){
                    lastAttempt=android.os.SystemClock.elapsedRealtime()
                    if(::mediaSession.isInitialized)mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"AA718 session retry")
                }
                delay(1000)
            }
        }
    }
    private var aaInit717=false''')
# Preserve existing A method name for compatibility; B owns the actual lifecycle.
span(p,'    internal fun initAa717(){','    internal fun carController705','''    internal fun initAa717(){syncAa718()}
''')
edit(p,'        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 controller "','        syncAa718()\n        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 controller "')
edit(p,'            inCar = now\n','            inCar = now\n            syncAa718()\n')
edit(p,'        calSessions704++\n','        calSessions704++\n        syncAa718()\n')
edit(p,'        calSessions704=(calSessions704-1).coerceAtLeast(0)\n','        calSessions704=(calSessions704-1).coerceAtLeast(0)\n        syncAa718()\n')
edit(p,'        ensureUpdateVpn711("MusicService ready")','        ensureUpdateVpn711("MusicService ready")\n        syncAa718()')
span(p,'        scope.launch {\n            val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe\n            while(true){\n                kotlinx.coroutines.delay(20_000L)','        setMediaNotificationProvider(','''        radioProgramPrefs718.registerOnSharedPreferenceChangeListener(programListener718)
        PolarisRadioBrowsePrograms(this,scope){radioChanged718()}.start()
''')
edit(p,'        polarisClearAaWatcher()\n        com.dd3boh.outertune.polaris.PolarisRouteIpProbe.detach','''        aaModeJob718?.cancel()
        aaCallback718?.let{cb->runCatching{getSystemService<ConnectivityManager>()?.unregisterNetworkCallback(cb)}}
        radioProgramPrefs718.unregisterOnSharedPreferenceChangeListener(programListener718)
        polarisClearAaWatcher()
        com.dd3boh.outertune.polaris.PolarisRouteIpProbe.detach''')
edit(p,'                com.dd3boh.outertune.polaris.RadioBass702.Level.OFF->R.drawable.polaris714_bass_0','                com.dd3boh.outertune.polaris.RadioBass702.Level.OFF->R.drawable.polaris718_bass_off')
edit(p,'                com.dd3boh.outertune.polaris.RadioBass702.Level.ON->R.drawable.polaris714_bass_2','                com.dd3boh.outertune.polaris.RadioBass702.Level.ON->R.drawable.polaris718_bass_on')
# AA while paused: keep the existing media notification in foreground only for a real media item.
edit(p,'        if (startInForegroundRequired || activePlayer.isPlaying || isCasting || !dataStore.get(KeepAliveKey, false)) {\n            super.onUpdateNotification(session, startInForegroundRequired || isCasting)\n        }','''        val aaHold=carActive704 && activePlayer.mediaItemCount>0
        if (startInForegroundRequired || activePlayer.isPlaying || isCasting || aaHold || !dataStore.get(KeepAliveKey, false)) {
            if(aaHold&&!startInForegroundRequired&&!isCasting){
                try{super.onUpdateNotification(session,true)}
                catch(e:Exception){
                    com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA718 foreground refused "+e.javaClass.simpleName)
                    super.onUpdateNotification(session,false)
                }
            }else super.onUpdateNotification(session,startInForegroundRequired||isCasting)
        }''')
p=h/"playback/MediaLibrarySessionCallback.kt"
edit(p,'            if(landingJob709?.isActive==true || service.vpnRefreshing716())return','            if(!service.aaCatalogueAllowed718() || landingJob709?.isActive==true || service.vpnRefreshing716())return')
# Avoid losing catalogue updates when a selected tab is visible in the native CAL screen.
p=h/"playback/AutoCar.kt"
edit(p,'                if (tab == Polaris613Nav.STREAM &&\n                    lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)) {\n                    load(Polaris613Nav.STREAM)','                if (tab in listOf(Polaris613Nav.STREAM,Polaris613Nav.RADIO) &&\n                    lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)) {\n                    load(tab)')
# State-specific icon names defeat stale AA resource caches. Transparent letters in the filled icon.
draw=root/"app/src/main/res/drawable"
off=(draw/"polaris714_bass_0.xml").read_text()
(draw/"polaris718_bass_off.xml").write_text(off)
letters="M4.6,9 H6.4 Q8.2,9 8.2,10.6 Q8.2,11.5 7.4,11.9 Q8.5,12.2 8.5,13.4 Q8.5,15 6.5,15 H4.6 Z M5.7,10 V11.5 H6.3 Q7,11.5 7,10.75 Q7,10 6.3,10 Z M5.7,12.5 V14 H6.4 Q7.3,14 7.3,13.25 Q7.3,12.5 6.4,12.5 Z M8.7,15 L10.5,9 H11.7 L13.5,15 H12.3 L11.9,13.6 H10.3 L9.9,15 Z M10.6,12.6 H11.6 L11.1,10.7 Z M13.5,14.6 L14,13.6 Q15,14.1 15.8,14 Q16.7,13.9 16.4,13.2 Q16.1,12.9 15.3,12.6 Q13.6,12 13.7,10.6 Q13.8,8.8 15.7,8.9 Q16.6,8.9 17.5,9.4 L17,10.4 Q15.3,9.6 14.9,10.5 Q14.7,11.1 16,11.5 Q17.8,12.2 17.7,13.5 Q17.6,15.2 15.7,15.1 Q14.3,15 13.5,14.6 Z M18,14.6 L18.5,13.6 Q19.4,14.1 20.1,14 Q20.8,13.9 20.6,13.2 Q20.3,12.9 19.5,12.6 Q17.9,12 18,10.6 Q18.1,8.8 20,8.9 Q20.9,8.9 21.6,9.4 L21.2,10.4 Q19.6,9.6 19.2,10.5 Q19,11.1 20.3,11.5 Q21.8,12.2 21.7,13.5 Q21.6,15.2 19.9,15.1 Q18.7,15 18,14.6 Z"
(draw/"polaris718_bass_on.xml").write_text('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24"><path android:fillColor="#FFFFFFFF" android:fillType="evenOdd" android:pathData="M12,1.7 A10.3,10.3 0,1,1 12,22.3 A10.3,10.3 0,1,1 12,1.7 Z '+letters+'"/></vector>')
# Existing tests must explicitly test EQ alone rather than treating its delay as a gain error.
test=root/"app/src/test/java/com/dd3boh/outertune/playback"
edit(test/"PolarisEq717Test.kt","PolarisEq717.Settings(true,gains)","PolarisEq717.Settings(true,gains,limiter=false)")
(test/"PolarisLimiter718Test.kt").write_text('''package com.dd3boh.outertune.playback
import org.junit.Test
import org.junit.Assert.*
import kotlin.math.*
class PolarisLimiter718Test{
    @Test fun ceilingStereoAndDuration(){
        val lim=PolarisLimiter718(48000,2)
        val out=DoubleArray(2)
        var frames=0
        var peak=0.0
        fun accept(v:DoubleArray){
            frames++
            peak=max(peak,abs(v[0]))
            assertEquals(v[0]*0.5,v[1],1e-10)
        }
        for(i in 0 until 48000){
            val x=if(i in 12000..15000)1.7*sin(i*0.1) else 0.2*sin(i*0.1)
            if(lim.push(doubleArrayOf(x,x*0.5),out))accept(out)
        }
        lim.drain(::accept)
        assertEquals(48000,frames)
        assertTrue(peak<=10.0.pow(-1.0/20)+1e-10)
        assertTrue(lim.maxReduction>4.0)
    }
    @Test fun quietSignalUnchangedEvenForShortTrack(){
        val l=PolarisLimiter718(48000,2)
        val out=DoubleArray(2)
        val got=mutableListOf<Double>()
        for(i in 0 until 100)assertFalse(l.push(doubleArrayOf(i/1000.0,-i/1000.0),out))
        l.drain{got.add(it[0])}
        assertEquals((0 until 100).map{it/1000.0},got)
    }
}
''')
print("PASS AA718 session, radio invalidation, independent EQ lookahead and stereo tests")
