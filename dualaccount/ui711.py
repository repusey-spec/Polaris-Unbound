#!/usr/bin/env python3
"""7.11: update VPN recovery, non-transport bass controls, current-session report."""
from pathlib import Path
import sys,re
mode=sys.argv[1]
root=Path(sys.argv[2])
def one(s,a,b):
    assert s.count(a)==1,(a[:180],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b): p.write_text(one(p.read_text(),a,b))
if mode=="core":
    base=root/"base/src/main/java/com/windscribe/vpn"
    p=base/"workers/worker/BootWorker.kt"
    s=p.read_text()
    s=one(s,'            if (vpnConnectionStateManager.state.value.status != VPNState.Status.Disconnected) {','''            if(inputData.getString(KEY_REASON)==REASON_APP_UPDATED)
                return restoreAfterUpdate711()
            if (vpnConnectionStateManager.state.value.status != VPNState.Status.Disconnected) {''')
    s=one(s,'        companion object {','''        // On package replacement the process and the old TUN are gone.
        // Do not declare success at service attachment. Connected is published
        // after the core's handshake and connectivity test.
        private suspend fun restoreAfterUpdate711(): Result {
            suspend fun wants():Boolean {
                val input=policyInputs.current()
                return ConnectionPolicy.shouldConnectOnStart(input,ConnectionPolicy.StartReason.AppUpdate) &&
                    !applicationContext.getSharedPreferences("polaris_vpn_631",0).getBoolean("proxy_only",false) &&
                    input.serviceMode !is ConnectionPolicy.ServiceMode.Paused &&
                    input.serviceMode !is ConnectionPolicy.ServiceMode.AccountBlocked &&
                    input.serviceMode !is ConnectionPolicy.ServiceMode.AuthFailed &&
                    (input.accountStatus==null ||
                     input.accountStatus==com.windscribe.vpn.model.User.AccountStatus.Okay ||
                     input.isConnectingToConfigured)
            }
            fun note(message:String) {
                logger.info("VPN711 "+message)
                android.util.Log.i("PolarisVpn711",message)
            }
            fun retry(message:String):Result {
                note(message+" attempt="+runAttemptCount)
                return if(runAttemptCount<3)Result.retry() else Result.failure()
            }
            if(!wants()){note("restore skipped: no authorized connection intent");return Result.success()}
            if(android.net.VpnService.prepare(applicationContext)!=null){
                note("restore skipped: VPN consent required");return Result.failure()
            }
            if(vpnConnectionStateManager.isVPNConnected()){
                note("restore already connected");return Result.success()
            }
            val online=kotlinx.coroutines.withTimeoutOrNull(30_000L) {
                while(wants()&&!policyInputs.current().isOnline)kotlinx.coroutines.delay(500L)
                wants()&&policyInputs.current().isOnline
            }==true
            if(!wants())return Result.success()
            if(!online)return retry("restore waiting for physical network")
            // Let the existing cold-start watcher/session refresh settle first.
            kotlinx.coroutines.delay(1500L)
            if(!wants())return Result.success()
            if(vpnConnectionStateManager.state.value.status==VPNState.Status.Disconnected &&
               vpnConnectionStateManager.serviceMode.value !is ConnectionPolicy.ServiceMode.AwaitingSession){
                note("dispatch update restore")
                if(!shortcutStateManager.connectNow(ConnectSource.App))
                    return if(wants())retry("restore session not ready") else Result.success()
                if(serviceGate.await(HANDOFF_TIMEOUT_MS)==null)
                    return if(wants())retry("restore service handoff timeout") else Result.success()
            }else note("restore observes existing attempt")
            val connected=kotlinx.coroutines.withTimeoutOrNull(105_000L){
                while(wants()&&!vpnConnectionStateManager.isVPNConnected())
                    kotlinx.coroutines.delay(1000L)
                vpnConnectionStateManager.isVPNConnected()
            }==true
            if(connected){note("restore verified core connected");return Result.success()}
            if(!wants()){note("restore stopped by user/account policy");return Result.success()}
            return retry("restore core not connected")
        }

        companion object {''')
    p.write_text(s)
    p=base/"workers/WindScribeWorkManager.kt"
    s=p.read_text()
    a=s.index("    fun connectOnBoot(reason: String)")
    b=s.index("\n    fun ",a+8)
    part=s[a:b]
    part=one(part,"ExistingWorkPolicy.REPLACE,","if(reason==BootWorker.REASON_APP_UPDATED) ExistingWorkPolicy.KEEP else ExistingWorkPolicy.REPLACE,")
    p.write_text(s[:a]+part+s[b:])
    print("PASS 7.11 VPN core: update handoff waits for connected; bounded retries, existing attempt, consent and user policy honored")
    sys.exit(0)

assert mode=="host"
host=root/"app/src/main/java/com/dd3boh/outertune"
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100710","versionCode = 100711")
edit(g,'versionName = "7.10"','versionName = "7.11"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.10","Polaris 7.11")
    if s!=t:p.write_text(t)

# Settings browsing and explicit commands are separate. Never advertise a bass
# option as playable, never apply a setting in onSetMediaItems, even for a
# stale 7.05-7.10 cached item. The legacy AA host may still navigate on an old
# cached play request, but the new tree cannot generate such a request.
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'''                    CarSearch.page(BassChoice710.levels.map { bassChoice710(it,actions) },page,pageSize)''','''                    CarSearch.page(BassChoice710.levels.map { bassChoice710(it,actions) },page,pageSize)''')
s=one(s,'''+" mode="+if(actions)"browse-action" else "legacy-play"''','''+" mode="+if(actions)"browse-action" else "radio-control"''')
s=one(s,'''                    CarSearch.page(listOf(bassChoice710(level,false,true)),page,pageSize)''','''                    CarSearch.page(listOf(bassChoice710(level,browser.maxCommandsForMediaItems>0,true)),page,pageSize)''')
s=one(s,'''                BassChoice710.ROOT -> {''','''                AaRoutes705.BASS, BassChoice710.ROOT -> {''')
s=one(s,'''            .setTitle(if(detail)"적용: "+name else name)
            .setSubtitle(if(detail)"호환 선택 · 재생 화면으로 이동할 수 있음" else if(selected)"선택됨" else null)
            .setArtworkUri(drawableUri(icon))
            .setIsBrowsable(actions&&!detail)
            .setIsPlayable(!actions||detail)
            .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM))
        if(actions&&!detail)metadata.setSupportedCommands(listOf(BassChoice710.command(level,selected)))''','''            .setTitle(name)
            .setSubtitle(if(!actions)"재생 화면 저음 버튼으로 변경" else if(selected)"선택됨 · 오른쪽 버튼으로 변경" else "오른쪽 버튼으로 선택")
            .setArtworkUri(drawableUri(icon))
            .setIsBrowsable(!detail)
            .setIsPlayable(false)
            .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM))
        if(actions)metadata.setSupportedCommands(listOf(BassChoice710.command(level,selected)))''')
s=one(s,'''        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(bassItem705(),null)''','''        if(mediaId==AaRoutes705.BASS)return@future LibraryResult.ofItem(
            bassRoot710().buildUpon().setMediaId(AaRoutes705.BASS).build(),null)''')
a=s.index('        val level710=request?.mediaId?.let{BassChoice710.choice(it)}')
b=s.index('        voiceRadio706?.cancel()',a)
s=s[:a]+'''        if(request!=null && (BassChoice710.choice(request.mediaId)!=null ||
                request.mediaId==BassChoice710.ROOT || AaRoutes705.bassItem(request.mediaId))) {
            PolarisErrorReport.record("AA711 blocked stale bass transport source="+controller.packageName)
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Bass settings are never playback"))
        }
'''+s[b:]
s=one(s,'''            PolarisErrorReport.record("AA710 selected="+level.name+" via=custom-action source="+controller.packageName)''','''            PolarisErrorReport.record("AA711 selected="+level.name+" via=custom-action source="+controller.packageName)
            service.refreshBassControl711()''')
# Custom browse result key is a string item id. Invalidate the actual parent
# with all four rows as well, so the previous selected row loses its marker.
s=one(s,'''        library.notifyChildrenChanged(BassChoice710.ROOT,4,null)''','''        library.notifyChildrenChanged(BassChoice710.ROOT,4,null)
        library.notifyChildrenChanged(AaRoutes705.BASS,4,null)''')
# Existing no-item custom session command is safe on the currently playing
# radio. A non-null stale item id may also arrive from a cached old UI.
a=s.index('        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {')
b=s.index('\n        }',a)+len('\n        }')
part=s[a:b]
assert 'RadioBass702.cycle(context)' in part
s=s[:a]+'''        if(customCommand.customAction==AaRoutes705.BASS_CYCLE) {
            val id=args.getString(MediaConstants.EXTRA_KEY_MEDIA_ID)
            if(id!=null && !AaRoutes705.bassItem(id))
                return Futures.immediateFuture(SessionResult(SessionResult.RESULT_ERROR_BAD_VALUE))
            val next=com.dd3boh.outertune.polaris.RadioBass702.cycle(context)
            PolarisErrorReport.record("AA711 selected="+next.name+" via=radio-custom-control source="+controller.packageName)
            (session as? MediaLibrarySession)?.let { refreshBass710(it) }
            service.refreshBassControl711()
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
        }'''+s[b:]
# Keep old callable helper safe too; no stale path may return playable.
a=s.index('    private fun bassItem705():MediaItem {')
b=s.index('    private fun polaris613Home(',a)
s=s[:a]+'''    private fun bassItem705():MediaItem =
        bassRoot710().buildUpon().setMediaId(AaRoutes705.BASS).build()

'''+s[b:]
# AA may reconnect while app restore or route check is still underway.
s=one(s,'''            scheduleLanding709(session,"AA connected",true)''','''            service.ensureUpdateVpn711("AA connected")
            scheduleLanding709(session,"AA connected",true)''')
s=one(s,'''                    scheduleLanding709(session,"stream opened")''','''                    service.ensureUpdateVpn711("stream opened")
                    scheduleLanding709(session,"stream opened")''')
p.write_text(s)

p=host/"playback/MusicService.kt"
s=p.read_text()
# Append one radio-only cycle button to the existing FM custom controls.
# Keep Streaming return, previous/next, play/pause unchanged.
s=one(s,'''            val fmLayout707=if(carActive704 && stream707!=null)listOf(''','''            val fmLayout707=(if(carActive704 && stream707!=null)listOf(''')
s=one(s,'''            )else emptyList()
            mediaSession.setCustomLayout(fmLayout707)''','''            )else emptyList()) + if(carActive704)listOf(
                CommandButton.Builder(CommandButton.ICON_SETTINGS)
                    .setCustomIconResId(R.drawable.polaris710_radio_on)
                    .setDisplayName("저음: "+com.dd3boh.outertune.polaris.RadioBass702.read(this).label)
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))
                    .build()
            )else emptyList()
            mediaSession.setCustomLayout(fmLayout707)''')
s=one(s,'''            val stamp707="FM:"+fmLayout707.size''','''            val stamp707="FM:"+fmLayout707.size+":"+com.dd3boh.outertune.polaris.RadioBass702.read(this).name''')
s=one(s,'''    private var lastLayout705=""''','''    private var lastLayout705=""
    private val updateVpnRequested711=java.util.concurrent.atomic.AtomicBoolean(false)
    internal fun refreshBassControl711() {
        scope.launch { if(::mediaSession.isInitialized)updateNotification() }
    }
    internal fun ensureUpdateVpn711(reason:String) {
        val app=applicationContext as? com.windscribe.vpn.Windscribe ?: return
        if(app.getSharedPreferences("polaris_vpn_631",0).getBoolean("proxy_only",false))return
        if(!app.preference.globalUserConnectionPreference)return
        if(app.vpnConnectionStateManager.state.value.status!=com.windscribe.vpn.backend.VPNState.Status.Disconnected)return
        val age=System.currentTimeMillis()-runCatching{
            packageManager.getPackageInfo(packageName,0).lastUpdateTime
        }.getOrDefault(0L)
        if(age !in 0L..600_000L)return
        if(!updateVpnRequested711.compareAndSet(false,true))return
        // Same unique update work as the core receiver; KEEP does not replace
        // a running recovery. Never start on ordinary AA attach after a manual off.
        runCatching {
            app.workManager.connectOnBoot(com.windscribe.vpn.workers.worker.BootWorker.REASON_APP_UPDATED)
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("VPN711 update restore requested by "+reason)
        }.onFailure {
            updateVpnRequested711.set(false)
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("VPN711 restore enqueue failed="+it.javaClass.simpleName)
        }
    }''')
s=one(s,'''                runCatching { mediaSession.notifyChildrenChanged(ROOT, Int.MAX_VALUE, null) }''','''                runCatching { mediaSession.notifyChildrenChanged(ROOT, Int.MAX_VALUE, null) }
                runCatching { mediaSession.notifyChildrenChanged(com.dd3boh.outertune.polaris.Polaris613Nav.STREAM, Int.MAX_VALUE, null) }''')
s=one(s,'''                    mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"VPN verified",true)
            }
        }''','''                    mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"VPN verified",true)
            }
        }
        scope.launch {
            val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
            while(true){
                kotlinx.coroutines.delay(20_000L)
                if(::mediaSession.isInitialized && carActive704 && route.healthy.value && !route.catalogReady709.value)
                    mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"catalogue retry")
            }
        }''')
p.write_text(s)
p=host/"polaris/PolarisRouteIpProbe.kt"
s=p.read_text()
s=one(s,'''                while (true) {
                    val started''','''                var quick711=0
                while (true) {
                    val started''')
s=one(s,'''                    delay((60_000L - (android.os.SystemClock.elapsedRealtime() - started)).coerceAtLeast(1000L))''','''                    if(!verified.value)catalogue709.value=false
                    val interval=if(!verified.value && quick711++<6)5_000L else 60_000L
                    if(verified.value)quick711=0
                    delay((interval - (android.os.SystemClock.elapsedRealtime() - started)).coerceAtLeast(1000L))''')
p.write_text(s)

# The complete TXT remains intact. The screen/copy now prioritize current
# process events and current VPN diagnostics rather than the end of old traces.
p=host/"polaris/PolarisErrorReport.kt"
s=p.read_text()
s=one(s,'    fun dump(context: Context): String = buildString {','''    fun preview711(report:String):String {
        val header=report.substringBefore("=== PLAYBACK / AUDIO / RESOURCES ===")
        val journal=report.substringAfter("=== PLAYBACK / AUDIO / RESOURCES ===","")
            .substringBefore("=== LAST APP CRASH ===").substringBefore("=== NATIVE ENGINE LOGS")
        val current=journal.lineSequence().filter{it.contains("session="+session+" ")}.toList()
        val important=current.filter{it.contains("AA710")||it.contains("AA711")||
            it.contains("AA709")||it.contains("VPN")||it.contains("Windscribe")||
            it.contains("ANR-watch")||it.contains("process-start")||it.contains("AA-state=")||
            it.contains("AA-controller")||it.contains("AA705 projection")}
        val native=report.substringAfter("=== NATIVE ENGINE LOGS","").substringBefore("=== CURRENT ENGINE HEALTH")
        val vpn=native.lineSequence().filter{it.contains("VPN711")||it.contains("app update")||
            it.contains("WireGuard handshake")||it.contains("VPN state changed")}.toList()
        val health=report.substringAfter("=== CURRENT ENGINE HEALTH ===","").substringBefore("=== PROCESS EXIT HISTORY")
        return buildString {
            append(header)
            appendLine("=== CURRENT PROCESS / PRIORITY AA & VPN ===")
            appendLine("session="+session+" currentEvents="+current.size)
            appendLine(important.takeLast(70).joinToString("\\n").takeLast(12_000))
            appendLine("=== CURRENT PROCESS / RECENT EVENTS ===")
            appendLine(current.takeLast(45).joinToString("\\n").takeLast(7_000))
            appendLine("=== VPN CORE / RECENT UPDATE DIAGNOSTICS (may include earlier run) ===")
            appendLine(vpn.takeLast(30).joinToString("\\n").takeLast(5_000))
            appendLine("=== CURRENT ENGINE HEALTH ===")
            appendLine(health.take(2_000))
            appendLine("[전체 기록 및 과거 ANR 스레드 추적은 TXT 공유]")
        }
    }

    fun dump(context: Context): String = buildString {''')
# Include trace timestamps to avoid confusing historical ANRs with this process.
s=one(s,'''appendLine("=== SYSTEM EXIT TRACE reason="+it.reason+" ===")''','''appendLine("=== SYSTEM EXIT TRACE time="+it.timestamp+" pid="+it.pid+" reason="+it.reason+" ===")''')
p.write_text(s)
p=next(host.rglob("PolarisReportActivity.kt"))
s=p.read_text()
s,n=re.subn(r'(?m)^(\s*)val preview=if\(report\.length>30_000\).*$',r'\1val preview=PolarisErrorReport.preview711(report)',s)
assert n==1,("report preview anchor",n)
p.write_text(s)
cb=(host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert '.setIsPlayable(!actions||detail)' not in cb
assert 'via=legacy-transport' not in cb
assert 'blocked stale bass transport' in cb
assert 'via=radio-custom-control' in cb
assert 'via=custom-action' in cb
assert 'preview711(report)' in p.read_text()
print("PASS 7.11: no playable bass choices, guarded stale requests, radio-only custom control, update recovery, current-process preview")
