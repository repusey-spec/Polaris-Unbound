#!/usr/bin/env python3
"""7.14: rebind AA actions and recover an interrupted update from the saved 7.13 tree."""
from pathlib import Path
import sys,re
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
draw=root/"app/src/main/res/drawable"
def one(s,a,b):
    assert s.count(a)==1,(a[:180],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100713","versionCode = 100714")
edit(g,'versionName = "7.13"','versionName = "7.14"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.13","Polaris 7.14")
    if s!=t:p.write_text(t)
# Preserve the approved geometry and Korean lettering; give the car new named
# resources AND new action IDs, rather than reusing the legacy action keys.
icons=[f"bass_{i}" for i in range(4)]+["stream_label","radio_label"]
for icon in icons:
    source=draw/f"polaris713_{icon}.xml"
    (draw/f"polaris714_{icon}.xml").write_bytes(source.read_bytes())
p=host/"playback/AaRoutes705.kt"
edit(p,'    const val BASS_DETAIL = "polaris:settings:706:bass-detail"','''    const val BASS_DETAIL = "polaris:settings:706:bass-detail"
    const val FM714 = "POLARIS_SWITCH_FM_714"
    const val STREAM714 = "POLARIS_RESUME_STREAM_714"
    val bass714 = (0..3).map { "POLARIS_BASS_CYCLE_714_"+it }
    fun isBassCycle(action:String)=action==BASS_CYCLE || action in bass714
    fun isStream(action:String)=action==STREAM || action==STREAM714
    fun isFm(action:String)=action==FM || action==FM714''')
p=host/"playback/MusicService.kt"
s=p.read_text()
for icon in icons:
    s=one(s,f"R.drawable.polaris713_{icon}",f"R.drawable.polaris714_{icon}")
s=one(s,'mediaSession = MediaLibrarySession.Builder(this, sessionPlayer, mediaLibrarySessionCallback)','''mediaSession = MediaLibrarySession.Builder(this, sessionPlayer, mediaLibrarySessionCallback)
            .setId("Polaris714")''')
s=one(s,'''    private val updateVpnRequested711=java.util.concurrent.atomic.AtomicBoolean(false)''','''    private var updateVpnJob714:Job?=null
    private var updateVpnDone714=false
    private val updateAge714 by lazy {
        runCatching { packageManager.getPackageInfo(packageName,0).lastUpdateTime }.getOrDefault(0L)
    }
    internal fun recentUpdate714():Boolean =
        System.currentTimeMillis()-updateAge714 in 0L..600_000L
    private fun vpnWanted714(core:com.windscribe.vpn.Windscribe):Boolean =
        !core.getSharedPreferences("polaris_vpn_631",0).getBoolean("proxy_only",false) &&
        core.preference.globalUserConnectionPreference &&
        android.net.VpnService.prepare(this)==null
    internal suspend fun awaitUpdateRoute714(timeout:Long):Boolean {
        if(!recentUpdate714())return true
        val core=applicationContext as? com.windscribe.vpn.Windscribe ?:return false
        if(core.getSharedPreferences("polaris_vpn_631",0).getBoolean("proxy_only",false))return true
        if(!vpnWanted714(core))return false
        ensureUpdateVpn711("stream awaiting route")
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        return kotlinx.coroutines.withTimeoutOrNull(timeout) {
            while(vpnWanted714(core)&&!route.healthy.value)delay(500L)
            vpnWanted714(core)&&route.healthy.value
        }==true
    }
    private fun log714(message:String) {
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA714 "+message)
    }''')
a=s.index('    internal fun ensureUpdateVpn711(reason:String) {')
b=s.index('    internal fun carController705(',a)
s=s[:a]+'''    internal fun ensureUpdateVpn711(reason:String) {
        // All callers, including a legacy getSession, converge on one bounded
        // supervisor. The existing VPN worker still owns consent/account policy.
        scope.launch {
            val core=applicationContext as? com.windscribe.vpn.Windscribe ?:return@launch
            if(!recentUpdate714() || !vpnWanted714(core) || updateVpnDone714 ||
                updateVpnJob714?.isActive==true)return@launch
            updateVpnJob714=scope.launch {
                val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
                for(attempt in 1..5){
                    if(!recentUpdate714() || !vpnWanted714(core))break
                    if(route.healthy.value){updateVpnDone714=true;break}
                    val state=core.vpnConnectionStateManager.state.value.status
                    log714("update VPN attempt="+attempt+" source="+reason+" state="+state)
                    if(state==com.windscribe.vpn.backend.VPNState.Status.Disconnected){
                        runCatching {
                            core.workManager.connectOnBoot(com.windscribe.vpn.workers.worker.BootWorker.REASON_APP_UPDATED)
                        }.onFailure { log714("update VPN enqueue="+it.javaClass.simpleName) }
                    }
                    // KEEP joins a running core recovery; subsequent ticks can
                    // retry a completed failed job, not create parallel tunnels.
                    for(tick in 1..70){
                        if(!vpnWanted714(core)||route.healthy.value)break
                        delay(500L)
                    }
                    if(route.healthy.value){updateVpnDone714=true;break}
                }
                log714("update VPN finished verified="+updateVpnDone714)
                if(::mediaSession.isInitialized)updateNotification()
            }
        }
    }
''' + s[b:]
# Refresh after service setup, projection changes, and explicit AA binding.
s=one(s,'if(now)refreshLikes702()','''if(now){
                    refreshLikes702()
                    ensureUpdateVpn711("projection active")
                }''')
s=one(s,'com.dd3boh.outertune.polaris.PolarisRouteIpProbe.attach(polarisProbeRadioCalls, playerCalls)','''com.dd3boh.outertune.polaris.PolarisRouteIpProbe.attach(polarisProbeRadioCalls, playerCalls)
        ensureUpdateVpn711("MusicService ready")''')
s=one(s,'''        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA-get-session source=" + controllerInfo.packageName)
        return mediaSession''','''        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA-get-session source=" + controllerInfo.packageName)
        if(AaRoutes705.carPackage(controllerInfo.packageName))ensureUpdateVpn711("AA getSession")
        return mediaSession''')
# Recover the saved music board even when the previous service's in-memory
# snapshot was lost in package replacement. Never invent a new song/queue.
s=one(s,'    internal fun resumeStream707():Boolean{','''    private fun hasSavedStream714():Boolean {
        if(stream707!=null)return true
        if(!qbInit.value || !dataStore.get(PersistentQueueKey,true))return false
        val q=queueBoard.getCurrentQueue() ?:return false
        return q.queue.getOrNull(q.queuePos)!=null
    }
    private fun savedStream714():Stream707? {
        stream707?.let { return it }
        if(!qbInit.value || !dataStore.get(PersistentQueueKey,true))return null
        val q=queueBoard.getCurrentQueue() ?:return null
        val item=q.queue.getOrNull(q.queuePos) ?:return null
        val copy=q.snapshot()
        return Stream707(copy,item.id,copy.lastSongPos.coerceAtLeast(0L),
            dataStore.get(RepeatModeKey,REPEAT_MODE_OFF))
    }
    internal fun resumeStream707():Boolean{''')
s=one(s,'        val saved=stream707 ?: return false','''        val saved=savedStream714() ?: return false
        log714("return music snapshot="+(if(stream707==null)"saved-board" else "live"))''')
# A new resource ID alone is insufficient for hosts with legacy action
# caching. Both API representations get the same versioned button list.
s=one(s,'val fmLayout707=(if(carActive704 && stream707!=null)listOf(','val fmLayout707=(if(carActive704 && hasSavedStream714())listOf(')
s=one(s,'''CommandButton.Builder().setCustomIconResId(R.drawable.polaris714_stream_label)
                    .setDisplayName("스트리밍")
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.STREAM,android.os.Bundle.EMPTY))''','''CommandButton.Builder(CommandButton.ICON_UNDEFINED)
                    .setCustomIconResId(R.drawable.polaris714_stream_label)
                    .setIconUri(android.net.Uri.parse("android.resource://"+packageName+"/drawable/polaris714_stream_label"))
                    .setDisplayName("스트리밍")
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.STREAM714,android.os.Bundle.EMPTY))''')
s=one(s,'''                CommandButton.Builder()
                    .setCustomIconResId(bassIcon712)
                    .setDisplayName("BASS · 저음줄임: "+currentBass712.label)
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))''','''                CommandButton.Builder(CommandButton.ICON_UNDEFINED)
                    .setCustomIconResId(bassIcon712)
                    .setIconUri(android.net.Uri.parse("android.resource://"+packageName+"/drawable/"+resources.getResourceEntryName(bassIcon712)))
                    .setDisplayName("BASS · 저음줄임: "+currentBass712.label)
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.bass714[currentBass712.ordinal],android.os.Bundle.EMPTY))''')
s=one(s,'''                    listOf(CommandButton.Builder()
                        .setCustomIconResId(R.drawable.polaris714_radio_label)
                        .setDisplayName("라디오")
                        .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.FM,android.os.Bundle.EMPTY)).build())''','''                    listOf(CommandButton.Builder(CommandButton.ICON_UNDEFINED)
                        .setCustomIconResId(R.drawable.polaris714_radio_label)
                        .setIconUri(android.net.Uri.parse("android.resource://"+packageName+"/drawable/polaris714_radio_label"))
                        .setDisplayName("라디오")
                        .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.FM714,android.os.Bundle.EMPTY)).build())''')
s=one(s,'com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA707 FM return button="+fmLayout707.size)','''log714("FM controls="+fmLayout707.joinToString(","){it.sessionCommand?.customAction.orEmpty()+":"+it.iconResId+":"+it.displayName})''')
s=one(s,'com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA705 layout car=true commands="+fingerprint)','''log714("stream controls="+layout.joinToString(","){it.sessionCommand?.customAction.orEmpty()+":"+it.iconResId+":"+it.displayName})''')
# The projection observable can arrive late after package replacement even
# when a real AA controller has already connected. Only accept those two
# signals, and only relax the projection requirement in the update window.
s=one(s,'''        if (!polarisWaitForAaProjection()) {
            Log.i(TAG, "Polaris AA auto resume withheld: no projection")
            return false
        }''','''        val ready=if(recentUpdate714())withContext(Dispatchers.Main){
            kotlinx.coroutines.withTimeoutOrNull(90_000L){
                while(carType.value!=androidx.car.app.connection.CarConnection.CONNECTION_TYPE_PROJECTION &&
                    aaControllers705.isEmpty())delay(250L)
                true
            }==true
        }else polarisWaitForAaProjection()
        if (!ready) {
            Log.i(TAG, "Polaris AA auto resume withheld: no projection")
            return false
        }''')
s=one(s,'carType.value != projection -> {','carType.value != projection && !(recentUpdate714() && aaControllers705.isNotEmpty()) -> {')
s=one(s,'''        if (!polarisAaStartReady()) return
        // All of it on the main thread''','''        if (!polarisAaStartReady()) return
        // Automatic music after an update must wait for the verified tunnel.
        // Radio is independent and retains its physical-network bypass.
        if(recentUpdate714() && PolarisLastSource.radioToResume(this)==null){
            if(!awaitUpdateRoute714(175_000L)){log714("auto music withheld: route unverified");return}
            if(!polarisAaStartReady())return
        }
        // All of it on the main thread''')
s=one(s,'''            if (!qbInit.value) {
                initQueue(onlyIfNeeded = true)
                resumeOnLaunchIfAsked()
            }''','''            if (!qbInit.value) {
                initQueue(onlyIfNeeded = true)
                resumeOnLaunchIfAsked()
            }else if(recentUpdate714()) resumeOnLaunchIfAsked()''')
p.write_text(s)
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'''                .add(SessionCommand(AaRoutes705.STREAM, Bundle.EMPTY))''','''                .add(SessionCommand(AaRoutes705.STREAM, Bundle.EMPTY))
                .add(SessionCommand(AaRoutes705.FM714, Bundle.EMPTY))
                .add(SessionCommand(AaRoutes705.STREAM714, Bundle.EMPTY))
                .apply { AaRoutes705.bass714.forEach { add(SessionCommand(it,Bundle.EMPTY)) } }''')
s=one(s,'''        if(customCommand.customAction==AaRoutes705.STREAM){
            voiceRadio706?.cancel()
            voiceRadio706=null
            val ok=service.resumeStream707()
            return Futures.immediateFuture(SessionResult(if(ok)SessionResult.RESULT_SUCCESS else SessionResult.RESULT_ERROR_BAD_VALUE))
        }''','''        if(AaRoutes705.isStream(customCommand.customAction))return scope.future {
            voiceRadio706?.cancel()
            voiceRadio706=null
            val station=session.player.currentMediaItem?.mediaId
            withTimeoutOrNull(QUEUES_LOADED_TIMEOUT_MS){service.queuesLoadedOnce.await()}
            if(!service.awaitUpdateRoute714(25_000L) ||
                station!=session.player.currentMediaItem?.mediaId){
                PolarisErrorReport.record("AA714 return deferred: route/source changed")
                return@future SessionResult(SessionResult.RESULT_ERROR_BAD_VALUE)
            }
            val ok=service.resumeStream707()
            SessionResult(if(ok)SessionResult.RESULT_SUCCESS else SessionResult.RESULT_ERROR_BAD_VALUE)
        }''')
s=one(s,'if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {','if(AaRoutes705.isBassCycle(customCommand.customAction)) {')
s=one(s,'if(customCommand.customAction==AaRoutes705.FM ||','if(AaRoutes705.isFm(customCommand.customAction) ||')
s=one(s,'''            val items = try {
                if (fault?.empty == true) null else resumptionItems()''','''            val items = try {
                if (fault?.empty == true) null
                else if(service.recentUpdate714() && PolarisLastSource.radioToResume(context)==null &&
                    AaRoutes705.carPackage(controller.packageName) && !service.awaitUpdateRoute714(25_000L)) {
                    PolarisErrorReport.record("AA714 explicit resume deferred: route unverified")
                    null
                } else resumptionItems()''')
p.write_text(s)
# Package-replaced receiver only queues authorized VPN work. Never launch an
# activity, force consent, open a second tunnel or start music in background.
p=host/"polaris/PolarisUpdateReceiver714.kt"
p.write_text('''package com.dd3boh.outertune.polaris

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.VpnService
import com.windscribe.vpn.Windscribe
import com.windscribe.vpn.workers.worker.BootWorker

class PolarisUpdateReceiver714 : BroadcastReceiver() {
    override fun onReceive(context:Context,intent:Intent) {
        if(intent.action!=Intent.ACTION_MY_PACKAGE_REPLACED)return
        val core=context.applicationContext as? Windscribe ?:return
        if(core.getSharedPreferences("polaris_vpn_631",0).getBoolean("proxy_only",false) ||
            !core.preference.globalUserConnectionPreference || VpnService.prepare(context)!=null)return
        runCatching {
            core.workManager.connectOnBoot(BootWorker.REASON_APP_UPDATED)
            PolarisErrorReport.record("AA714 package replaced: authorized VPN restore queued")
        }.onFailure { PolarisErrorReport.record("AA714 package replaced enqueue="+it.javaClass.simpleName) }
    }
}
''')
p=root/"app/src/main/AndroidManifest.xml"
edit(p,'        <receiver android:name=".polaris.PolarisBootReceiver" android:exported="false">','''        <receiver android:name=".polaris.PolarisUpdateReceiver714" android:exported="false">
            <intent-filter><action android:name="android.intent.action.MY_PACKAGE_REPLACED" /></intent-filter>
        </receiver>
        <receiver android:name=".polaris.PolarisBootReceiver" android:exported="false">''')
# Source gates: preserve old settings aliases and exact approved artwork.
for icon in icons:
    assert (draw/f"polaris713_{icon}.xml").read_bytes()==(draw/f"polaris714_{icon}.xml").read_bytes()
ms=(host/"playback/MusicService.kt").read_text()
cb=(host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert all("R.drawable.polaris714_"+i in ms for i in icons)
assert ms.count("setIconUri(android.net.Uri.parse(")>=5
assert "BassChoice710.fromCommand" in cb and "AA712 selected=" in cb
assert "AaRoutes705.isBassCycle" in cb and "awaitUpdateRoute714" in cb
print("PASS 7.14 source: versioned AA actions, explicit icon URIs, same settings, bounded update restore, saved queue fallback")
