#!/usr/bin/env python3
"""7.09: settings-only CAL trial, nonblocking AA streaming startup, ANR diagnostics."""
from pathlib import Path
import sys, re, xml.etree.ElementTree as ET
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
dual=root/"app/src/main/java/app/polaris/dualaccount"
def one(s,a,b):
    assert s.count(a)==1,(a[:150],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b): p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100708","versionCode = 100709")
edit(g,'versionName = "7.08"','versionName = "7.09"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.08","Polaris 7.09")
    if s!=t:p.write_text(t)

# Settings-only trial: retain the legacy media service, the settings CAL service
# and its registration. Do not advertise the experimental full media CAL
# service at API 6; MediaPlaybackTemplate officially requires API 8.
p=root/"app/src/main/AndroidManifest.xml"
s=p.read_text()
s=one(s,'''            android:name="androidx.car.app.minCarApiLevel"
            android:value="8"''','''            android:name="androidx.car.app.minCarApiLevel"
            android:value="6"''')
s=one(s,'''            android:name=".playback.AutoCarService"
            android:enabled="$'''+'''{carScreens}"''','''            android:name=".playback.AutoCarService"
            android:enabled="false"''')
p.write_text(s)
# Preserve the template descriptor for the SETTINGS service. The MEDIA
# component itself is explicitly disabled, and MusicService remains enabled.

# Official CarPendingIntent primary path; the older guarded implementation
# is retained as fallback if creation is rejected before dispatch.
p=host/"playback/AutoSettingsLink.kt"
s=p.read_text()
s=one(s,'        val screen = Intent(Intent.ACTION_VIEW).setComponent(ComponentName(context, AutoSettingsService::class.java))','''        val screen = Intent(Intent.ACTION_VIEW).setComponent(ComponentName(context, AutoSettingsService::class.java))
        try {
            val official=androidx.car.app.notification.CarPendingIntent.getCarApp(
                context,709,screen,PendingIntent.FLAG_UPDATE_CURRENT)
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA709 official settings PendingIntent created")
            return official
        } catch(e:RuntimeException) {
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA709 official settings creation failed="+e.javaClass.simpleName)
        }''')
p.write_text(s)
# Record binding/session even if the actual settings screen is never created.
p=host/"playback/AutoSettings.kt"
s=p.read_text()
s=one(s,'    override fun createHostValidator(): HostValidator = carHosts(this)','''    override fun createHostValidator(): HostValidator {
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA709 settings host validator requested")
        return carHosts(this)
    }''')
s=one(s,'    override fun onCreateSession(sessionInfo: SessionInfo): Session = object : Session() {','''    override fun onCreateSession(sessionInfo: SessionInfo): Session {
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA709 settings session created")
        return object : Session() {''')
s=one(s,'''            return RadioSettings702Screen(carContext)
        }
    }
}''','''            return RadioSettings702Screen(carContext)
        }
        }
    }
}''')
p.write_text(s)

# Keep the validated route separate from the catalogue. The icon requires
# BOTH; a successful empty catalogue is not a failure.
p=host/"polaris/PolarisRouteIpProbe.kt"
s=p.read_text()
s=one(s,'    val healthy = verified.asStateFlow()','''    val healthy = verified.asStateFlow()
    private val catalogue709 = MutableStateFlow(false)
    val catalogReady709 = catalogue709.asStateFlow()
    fun noteCatalog709(ok:Boolean) { catalogue709.value=ok && healthy.value }''')
s=one(s,'            healthy.collectLatest {','''            combine(healthy,catalogReady709){ route,catalog -> route && catalog }
                .distinctUntilChanged().collectLatest {''')
s=one(s,'                verified.value = false','''                verified.value = false
                catalogue709.value = false''')
s=one(s,'    fun icon(): Int = if (healthy.value)','    fun icon(): Int = if (healthy.value && catalogReady709.value)')
p.write_text(s)

# Separate the fast static AA landing from actual remote catalogue queries.
# Reuse account-keyed caches and per-slot mutexes; never cache a failed query
# as a successful empty page. An unconfigured account does not count as failed.
p=dual/"DualCarCatalog.kt"
s=p.read_text()
s=one(s,'    suspend fun landing(ctx:Context)=menu(ctx)+children(ctx,"dual7/mixed")','''    suspend fun landing(ctx:Context)=menu(ctx)+children(ctx,"dual7/mixed")

    private fun cachedPicks709(ctx:Context,slot:Slot):List<Track> {
        val a=AccountStore.read(ctx,slot)?:return emptyList()
        return picks[key(slot,a)]?.value?.items.orEmpty()
    }
    fun landingCached709(ctx:Context):List<MediaItem> {
        val a=cachedPicks709(ctx,Slot.REPUSY)
        val b=cachedPicks709(ctx,Slot.PARAN)
        val ai=a.map{it.id}.toSet();val bi=b.map{it.id}.toSet()
        return menu(ctx)+mix(a,b).map{t->
            song(ctx,"dual7/mixed",t,if(!displaySource(ctx))null else if(t.id in ai&&t.id in bi)"RP" else if(t.id in ai)"R" else "P","Recommendations")
        }
    }
    suspend fun refreshLanding709(ctx:Context):Boolean=coroutineScope {
        val configured=Slot.entries.filter{AccountStore.read(ctx,it)!=null}
        if(configured.isEmpty()){
            // No saved account is legitimate. Probe the public catalogue.
            return@coroutineScope publicQuery { YouTube.moodAndGenres().getOrThrow() } != null
        }
        configured.map { slot -> async {
            val a=AccountStore.read(ctx,slot)?:return@async false
            val k=key(slot,a)
            locks.getValue(slot).withLock {
                // A refresh after a new VPN/AA session must actually query,
                // not treat an old cache hit as proof that the service works.
                val page=query(ctx,slot,a){it.picks().first}
                if(page!=null)store(picks,k,page)
                com.dd3boh.outertune.polaris.PolarisErrorReport.record(
                    "AA709 catalogue slot="+slot.name+" ok="+(page!=null)+" count="+(page?.items?.size?:-1))
                page!=null
            }
        } }.awaitAll().all{it}
    }''')
# Report actual remote playlist failures, but allow a successful empty playlist.
s=one(s,'''            (fresh(lists[k])?:query(ctx,s,a){it.playlists()}?.also{store(lists,k,it)}?:lists[k]?.value)?.items.orEmpty()''','''            val cached=fresh(lists[k])
            val fetched=if(cached==null)query(ctx,s,a){it.playlists()} else null
            if(cached==null){
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA709 playlist slot="+s.name+" ok="+(fetched!=null)+" count="+(fetched?.items?.size?:-1))
                if(fetched!=null)store(lists,k,fetched)
                else com.dd3boh.outertune.polaris.PolarisRouteIpProbe.noteCatalog709(false)
            }
            (cached?:fetched?:lists[k]?.value)?.items.orEmpty()''')
p.write_text(s)

p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'            withSettings(params)','''            if(AaRoutes705.carPackage(browser.packageName)) withSettings(params) else params''')
# Actual onGetLibraryRoot logging, including the host/controller identity.
s=one(s,'    ): ListenableFuture<LibraryResult<MediaItem>> = Futures.immediateFuture(\n        LibraryResult.ofItem(\n            MediaItem.Builder()\n                .setMediaId(MusicService.ROOT)','''    ): ListenableFuture<LibraryResult<MediaItem>> {
        PolarisErrorReport.record("AA709 root source="+browser.packageName+" car="+AaRoutes705.carPackage(browser.packageName))
        return Futures.immediateFuture(
        LibraryResult.ofItem(
            MediaItem.Builder()
                .setMediaId(MusicService.ROOT)''')
s=one(s,'''            if(AaRoutes705.carPackage(browser.packageName)) withSettings(params) else params
        )
    )''','''            if(AaRoutes705.carPackage(browser.packageName)) withSettings(params) else params
        )
        )
    }''')
s=one(s,'            return app.polaris.dualaccount.DualCarCatalog.landing(context)','            return app.polaris.dualaccount.DualCarCatalog.landingCached709(context)')
s=one(s,'        service.carController705(controller,true)','''        service.carController705(controller,true)
        if(AaRoutes705.carPackage(controller.packageName) && session is MediaLibrarySession) {
            scheduleLanding709(session,"AA connected",true)
        }''')
# Scope is the existing callback scope, cancelled when MusicService releases.
# One concurrent job, bounded retries and a cooldown after unsuccessful attempts.
s=one(s,'    override fun onCustomCommand(\n','''    private val landingLock709=Any()
    private var landingJob709:kotlinx.coroutines.Job?=null
    private var landingAttempt709=0L
    internal fun scheduleLanding709(session:MediaLibrarySession,reason:String,force:Boolean=false) {
        synchronized(landingLock709) {
            if(landingJob709?.isActive==true)return
            val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
            if(!route.healthy.value)return
            if(!force&&route.catalogReady709.value)return
            val now=android.os.SystemClock.elapsedRealtime()
            if(!force&&landingAttempt709!=0L&&now-landingAttempt709<15_000L)return
            landingAttempt709=now
            landingJob709=scope.launch(kotlinx.coroutines.Dispatchers.IO){
                if(force)route.noteCatalog709(false)
                for(attempt in 1..3){
                    if(!route.healthy.value)break
                    val ok=app.polaris.dualaccount.DualCarCatalog.refreshLanding709(context)
                    route.noteCatalog709(ok)
                    PolarisErrorReport.record("AA709 refresh reason="+reason+" attempt="+attempt+" ready="+route.catalogReady709.value)
                    if(route.catalogReady709.value){
                        kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Main.immediate){
                            runCatching{session.notifyChildrenChanged(Polaris613Nav.STREAM,Int.MAX_VALUE,null)}
                            runCatching{session.notifyChildrenChanged(RadioCatalog.STREAMING_BROWSE_ROOT_ID,Int.MAX_VALUE,null)}
                            runCatching{session.notifyChildrenChanged(MusicService.ROOT,Int.MAX_VALUE,null)}
                            runCatching{session.notifyChildrenChanged("dual7/REPUSY",Int.MAX_VALUE,null)}
                            runCatching{session.notifyChildrenChanged("dual7/PARAN",Int.MAX_VALUE,null)}
                        }
                        break
                    }
                    if(attempt<3)kotlinx.coroutines.delay(if(attempt==1)3000L else 7000L)
                }
            }
        }
    }

    override fun onCustomCommand(
''')
s=one(s,'                Polaris613Nav.STREAM -> CarSearch.page(polaris613StreamingMenu(), page, pageSize)','''                Polaris613Nav.STREAM -> {
                    if(AaRoutes705.carPackage(browser.packageName))scheduleLanding709(session,"stream opened")
                    CarSearch.page(polaris613StreamingMenu(),page,pageSize)
                }''')
p.write_text(s)

p=host/"playback/MusicService.kt"
s=p.read_text()
s=one(s,'''        scope.launch {
            com.dd3boh.outertune.polaris.PolarisRouteIpProbe.refreshes.collect {
                runCatching { mediaSession.notifyChildrenChanged(ROOT, Int.MAX_VALUE, null) }
            }
        }''','''        scope.launch {
            com.dd3boh.outertune.polaris.PolarisRouteIpProbe.refreshes.collect {
                runCatching { mediaSession.notifyChildrenChanged(ROOT, Int.MAX_VALUE, null) }
            }
        }
        scope.launch {
            com.dd3boh.outertune.polaris.PolarisRouteIpProbe.healthy.collect { ready ->
                if(ready && carActive704 && ::mediaSession.isInitialized)
                    mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"VPN verified",true)
            }
        }''')
p.write_text(s)

# Existing reporter already requests traces for ANR exit reason; a recovered
# ANR can instead appear on a later user-requested exit. Read any supplied
# trace (bounded, scrubbed, at most three), and capture a live main-thread
# stack when the UI heartbeat is stalled. No sensitive account data.
p=host/"polaris/PolarisErrorReport.kt"
s=p.read_text()
s=one(s,'''        record("process-start pid=$'''+'''{android.os.Process.myPid()} version=$'''+'''{BuildConfig.VERSION_NAME}/$'''+'''{BuildConfig.VERSION_CODE}")''','''        record("process-start pid=$'''+'''{android.os.Process.myPid()} version=$'''+'''{BuildConfig.VERSION_NAME}/$'''+'''{BuildConfig.VERSION_CODE}")
        watchMain709()''')
s=one(s,'    fun record(event: String) {','''    private fun watchMain709() {
        val main=android.os.Looper.getMainLooper()
        val handler=android.os.Handler(main)
        val pending=java.util.concurrent.atomic.AtomicLong(0L)
        CoroutineScope(SupervisorJob()+Dispatchers.Default).launch {
            var reported=false
            while(isActive){
                if(pending.get()==0L){
                    reported=false
                    pending.set(SystemClock.elapsedRealtime())
                    if(!handler.post{pending.set(0L)})pending.set(0L)
                }else{
                    val age=SystemClock.elapsedRealtime()-pending.get()
                    if(age>=5000L&&!reported&&pending.get()!=0L){
                        reported=true
                        record("ANR-watch709 main heartbeat delayed ms="+age)
                        main.thread.stackTrace.take(28).forEach { frame ->
                            record("ANR-watch709 main "+frame.className+"."+frame.methodName+":"+frame.lineNumber)
                        }
                    }
                }
                delay(1000L)
            }
        }
    }
    fun record(event: String) {''')
s=one(s,'                am.getHistoricalProcessExitReasons(null,0,12).forEach {','''                var traces709=0
                am.getHistoricalProcessExitReasons(null,0,12).forEach {''')
s=one(s,'''                    if(it.reason==android.app.ApplicationExitInfo.REASON_ANR) {
                        it.traceInputStream?.bufferedReader()?.use { r -> val chars=CharArray(24_000);val count=r.read(chars);if(count>0)appendLine(String(chars,0,count)) }
                    }''','''                    if(traces709<3)runCatching {
                        it.traceInputStream?.bufferedReader()?.use { r ->
                            traces709++
                            appendLine("=== SYSTEM EXIT TRACE reason="+it.reason+" ===")
                            val chars=CharArray(64_000)
                            var used=0
                            while(used<chars.size){
                                val count=r.read(chars,used,chars.size-used)
                                if(count<=0)break
                                used+=count
                            }
                            String(chars,0,used).lineSequence().forEach { line ->
                                appendLine(com.dd3boh.outertune.utils.ProblemLog.scrub(line))
                            }
                        }
                    }.onFailure { appendLine("exit-trace-unavailable="+it.javaClass.simpleName) }''')
p.write_text(s)
# Regression source gates before building the same package and signer.
m=ET.parse(root/"app/src/main/AndroidManifest.xml").getroot()
ns="{http://schemas.android.com/apk/res/android}"
svc={x.get(ns+"name"):x for x in m.findall("./application/service")}
assert svc[".playback.AutoCarService"].get(ns+"enabled")=="false"
assert svc[".playback.AutoSettingsService"].get(ns+"exported")=="true"
assert any(x.get(ns+"name")=="androidx.car.app.minCarApiLevel" and x.get(ns+"value")=="6" for x in m.findall("./application/meta-data"))
assert 'CarPendingIntent.getCarApp(' in (host/"playback/AutoSettingsLink.kt").read_text()
assert 'landingCached709(context)' in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert 'healthy.value && catalogReady709.value' in (host/"polaris/PolarisRouteIpProbe.kt").read_text()
assert 'setOnSelectedListener' in (host/"playback/AutoCar.kt").read_text()
print("PASS 7.09 source gates: settings-only API6, official intent, asynchronous landing, catalogue-aware route icon, bounded diagnostics")
