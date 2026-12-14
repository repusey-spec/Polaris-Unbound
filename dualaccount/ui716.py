#!/usr/bin/env python3
"""7.16: verify the media backend, not merely the VPN IP; repair settings presentation."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def edit(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(str(p),a[:100],s.count(a))
    p.write_text(s.replace(a,b,1))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100715","versionCode = 100716")
edit(g,'versionName = "7.15"','versionName = "7.16"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text(); t=s.replace("Polaris 7.15","Polaris 7.16")
    if s!=t:p.write_text(t)

p=host/"playback/MusicService.kt"
s=p.read_text()
a=s.index("    private suspend fun refreshVpn715(")
b=s.index("    // A dual-account play request",a)
s=s[:a]+'''    internal fun vpnRefreshing716()=aaVpnRecovery715?.isActive==true

    private suspend fun refreshVpn715(core:com.windscribe.vpn.Windscribe):Boolean {
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        if(!vpnWanted714(core))return false
        fun report(s:String)=com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA716 VPN "+s)
        route.invalidate715()
        core.autoConnectionManager.reset()
        // The VPN core may return before the newly connected network is usable.
        val connected=kotlinx.coroutines.withTimeoutOrNull(40_000L) {
            core.autoConnectionManager.connectInForeground(com.windscribe.vpn.backend.utils.ConnectSource.User)
        }==true
        report("connect result="+connected+" state="+core.vpnConnectionStateManager.state.value.status)
        val verified=kotlinx.coroutines.withTimeoutOrNull(30_000L) {
            repeat(5){
                if(!vpnWanted714(core))return@withTimeoutOrNull false
                if(route.verifyFresh715(core))return@withTimeoutOrNull true
                delay(1_000L)
            }
            false
        }==true
        report("IP route verified="+verified)
        if(!verified || !vpnWanted714(core))return false
        // Drop obsolete stream URLs and idle sockets using the existing network-change path.
        streamAddresses.forgetAll()
        runCatching { playerStreamClient.connectionPool.evictAll() }
        runCatching { SabrOver.forgetConnections() }
        runCatching { YouTube.forgetIdleConnections() }
        report("idle network connections cleared")
        // Only a successful actual catalogue request counts as a complete refresh.
        val ready=kotlinx.coroutines.withTimeoutOrNull(55_000L) {
            repeat(3){ attempt ->
                if(!vpnWanted714(core) || !route.healthy.value)return@withTimeoutOrNull false
                val ok=app.polaris.dualaccount.DualCarCatalog.refreshLanding709(this@MusicService)
                route.noteCatalog709(ok)
                report("backend attempt="+(attempt+1)+" ready="+route.catalogReady709.value)
                if(route.catalogReady709.value)return@withTimeoutOrNull true
                if(attempt<2)delay(2_000L)
            }
            false
        }==true
        report("refresh complete backend="+ready)
        if(ready && ::mediaSession.isInitialized)
            mediaLibrarySessionCallback.publishLanding716(mediaSession)
        return ready
    }

''' +s[b:]
# Avoid resetting a verified catalogue immediately after the new direct probe.
s=s.replace('mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"VPN refresh 715",true)','mediaLibrarySessionCallback.publishLanding716(mediaSession)')
s=s.replace('mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"browse VPN refresh 715",true)','mediaLibrarySessionCallback.publishLanding716(mediaSession)')
s=s.replace('mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"manual VPN refresh 715",true)','mediaLibrarySessionCallback.publishLanding716(mediaSession)')
s=s.replace('vpnRefreshLabel715="서버 갱신 중"','vpnRefreshLabel715="VPN 및 미디어 서버 확인 중"')
s=s.replace('if(ok)"VPN 갱신 완료" else "VPN 갱신 실패 · 다시 선택"','if(ok)"VPN · 미디어 연결 완료" else "미디어 연결 실패 · 다시 선택"')
s=s.replace('runCatching{mediaSession.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,5,null)}','runCatching{mediaSession.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,5,null)}\n            runCatching{mediaSession.notifyChildrenChanged(AaRoutes705.SETTINGS_715,5,null)}\n            runCatching{mediaSession.notifyChildrenChanged(com.dd3boh.outertune.polaris.Polaris613Nav.HOME,Int.MAX_VALUE,null)}')
p.write_text(s)

p=host/"playback/AaRoutes705.kt"
edit(p,'    const val SETTINGS = "polaris:settings:705"','''    const val SETTINGS = "polaris:settings:716"
    const val SETTINGS_715 = "polaris:settings:705"''')
edit(p,'id==SETTINGS || id==LEGACY_SETTINGS','id==SETTINGS || id==SETTINGS_715 || id==LEGACY_SETTINGS')

p=host/"playback/MediaLibrarySessionCallback.kt"
edit(p,"    private val landingLock709=Any()",'''    internal fun publishLanding716(session:MediaLibrarySession){
        for(id in listOf(Polaris613Nav.STREAM,Polaris613Nav.HOME,
            RadioCatalog.STREAMING_BROWSE_ROOT_ID,MusicService.ROOT,"dual7/REPUSY","dual7/PARAN",
            AaRoutes705.SETTINGS,AaRoutes705.SETTINGS_715,AaRoutes705.LEGACY_SETTINGS)){
            runCatching{session.notifyChildrenChanged(id,Int.MAX_VALUE,null)}
        }
    }

    private val landingLock709=Any()''')
edit(p,"            if(landingJob709?.isActive==true)return","            if(landingJob709?.isActive==true || service.vpnRefreshing716())return")
edit(p,'''                    if(attempt<3)kotlinx.coroutines.delay(if(attempt==1)3000L else 7000L)
                }
            }''','''                    if(attempt<3)kotlinx.coroutines.delay(if(attempt==1)3000L else 7000L)
                }
                // The old loop retried the same failing endpoint indefinitely.
                // Once its bounded attempts fail, enter the shared recovery path.
                if(!route.catalogReady709.value && route.healthy.value){
                    kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Main.immediate){
                        PolarisErrorReport.record("AA716 VPN catalogue retries exhausted")
                        service.recoverBrowseVpn715()
                    }
                }
            }''')
edit(p,"                AaRoutes705.SETTINGS, AaRoutes705.LEGACY_SETTINGS -> {","                AaRoutes705.SETTINGS, AaRoutes705.SETTINGS_715, AaRoutes705.LEGACY_SETTINGS -> {")
edit(p,"        library.notifyChildrenChanged(AaRoutes705.SETTINGS,5,null)","        library.notifyChildrenChanged(AaRoutes705.SETTINGS,5,null)\n        library.notifyChildrenChanged(AaRoutes705.SETTINGS_715,5,null)")
# Keep the legacy explicit click fallback for the host with maxActions=0. Do not replace playback.
# Version the item ID and keep the old cached ID accepted.
edit(p,'.setMediaId("polaris:settings:715:vpn-refresh")','.setMediaId("polaris:settings:716:vpn-refresh")')
edit(p,'if(mediaId=="polaris:settings:715:vpn-refresh")','if(mediaId in setOf("polaris:settings:715:vpn-refresh","polaris:settings:716:vpn-refresh"))')
edit(p,'if(request?.mediaId=="polaris:settings:715:vpn-refresh"){','if(request?.mediaId in setOf("polaris:settings:715:vpn-refresh","polaris:settings:716:vpn-refresh")){')
edit(p,'            if(AaRoutes705.carPackage(controller.packageName))service.manualVpnRefresh715()','''            if(AaRoutes705.carPackage(controller.packageName)){
                PolarisErrorReport.record("AA716 VPN legacy settings action accepted")
                service.manualVpnRefresh715()
            }''')

# A real Car App settings action doesn't masquerade as a song selection.
p=host/"playback/AutoCar.kt"
edit(p,'''        val template=ListTemplate.Builder()
        if(carContext.carAppApiLevel>=7){
            template.setHeader(Header.Builder().setTitle("라디오 저음줄임").setStartHeaderAction(Action.BACK).build())
        }else{
            template.setTitle("라디오 저음줄임").setHeaderAction(Action.BACK)
        }''','''        val vpnAction=Action.Builder().setTitle("VPN 갱신").setOnClickListener {
            val svc=MusicService.alive()
            if(svc!=null){
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA716 VPN native settings action accepted")
                svc.manualVpnRefresh715()
            }
            androidx.car.app.CarToast.makeText(carContext,
                if(svc!=null)"VPN 및 미디어 연결 확인 중" else "Polaris 연결 후 다시 시도",
                androidx.car.app.CarToast.LENGTH_SHORT).show()
        }.build()
        val template=ListTemplate.Builder()
        if(carContext.carAppApiLevel>=7){
            template.setHeader(Header.Builder().setTitle("Settings").setStartHeaderAction(Action.BACK)
                .addEndHeaderAction(vpnAction).build())
        }else{
            template.setTitle("Settings").setHeaderAction(Action.BACK)
                .setActionStrip(androidx.car.app.model.ActionStrip.Builder().addAction(vpnAction).build())
        }''')

p=root/"app/src/main/java/app/polaris/dualaccount/DualCarCatalog.kt"
edit(p,'''    private suspend fun <T> query(ctx:Context,s:Slot,a:Account,block:suspend (Library)->T):T?=try{
        withContext(Dispatchers.IO){withTimeout(18000){Library(a).use{it.validate();block(it)}}}
            .takeIf{AccountStore.read(ctx,s)?.let{key(s,it)}==key(s,a)}
    }catch(e:TimeoutCancellationException){null}catch(e:CancellationException){throw e}catch(e:Exception){null}''','''    private suspend fun <T> query(ctx:Context,s:Slot,a:Account,block:suspend (Library)->T):T? {
        var phase="client"
        fun logFailure(reason:String){
            com.dd3boh.outertune.polaris.PolarisErrorReport.record(
                "AA716 VPN media query slot="+s.name+" phase="+phase+" error="+reason)
        }
        return try{
            withContext(Dispatchers.IO){withTimeout(18000){
                Library(a).use{
                    phase="account"
                    it.validate()
                    phase="media"
                    block(it)
                }
            }}.takeIf{AccountStore.read(ctx,s)?.let{key(s,it)}==key(s,a)}
        }catch(e:TimeoutCancellationException){logFailure("Timeout");null}
        catch(e:CancellationException){throw e}
        catch(e:Exception){logFailure(e.javaClass.simpleName);null}
    }''')
print("PASS 7.16 patches: catalogue-triggered VPN recovery, backend verified result, native settings action and legacy IDs")
