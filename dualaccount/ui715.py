#!/usr/bin/env python3
"""7.15: bounded AA online playback VPN recovery, applied to exact 7.14 source."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def edit(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(str(p),a[:100],s.count(a))
    p.write_text(s.replace(a,b,1))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100714","versionCode = 100715")
edit(g,'versionName = "7.14"','versionName = "7.15"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text(); t=s.replace("Polaris 7.14","Polaris 7.15")
    if s!=t:p.write_text(t)

p=host/"polaris/PolarisRouteIpProbe.kt"
edit(p,"    fun icon(): Int",'''    // Do not reuse the previous minute's IP check after a server refresh.
    suspend fun verifyFresh715(app:Windscribe):Boolean {
        val f=current.value ?: return false
        if(!activeVpn(app))return false
        val id=app.vpnConnectionStateManager.state.value.connectionId
        val (r,m)=measure(f)
        val ok=activeVpn(app) && id==app.vpnConnectionStateManager.state.value.connectionId &&
            r.ip!=null && m.ip!=null && r.ip!=m.ip
        verified.value=ok
        if(!ok)catalogue709.value=false
        PolarisVpnReport.note("AA715 fresh route verified="+ok)
        return ok
    }
    fun invalidate715() {
        catalogue709.value=false
        verified.value=false
    }

    fun icon(): Int''')

p=host/"playback/MusicService.kt"
edit(p,"    private var updateVpnJob714:Job?=null",'''    private var aaVpnRecovery715:Job?=null
    private var lastVpnRecovery715:Long?=null
    private var playGeneration715=0L

    private fun recoverOnlineVpn715(id:String,error:PlaybackException,localSong:Boolean):Boolean {
        if(!carActive704 || isCasting || localSong || !isNetworkConnected.value ||
            !activePlayer.playWhenReady || activePlayer.currentMediaItem?.mediaId!=id ||
            readyFor==id ||
            downloadUtil.isDownloaded(id) || downloadCache.holdsWhole(id) ||
            playerCache.holdsWhole(id))return false
        val core=applicationContext as? com.windscribe.vpn.Windscribe ?:return false
        if(!vpnWanted714(core) || core.preference.sessionHash.isNullOrBlank() ||
            !core.userRepository.get().accountStatusOkay() || updateVpnJob714?.isActive==true)return false
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        // Do not reconnect for unavailable songs, age gates, or local/decoder faults.
        val passing=Recovery.kind(error)==Recovery.Kind.PASSING
        val connectionRejected=YTPlayerUtils.isConnectionTurnedAway(error)
        if(!passing && !connectionRejected && !YTPlayerUtils.isSignInWanted(error) &&
            !(error.errorCode==PlaybackException.ERROR_CODE_REMOTE_ERROR && !route.catalogReady709.value))return false
        if(YTPlayerUtils.isUnavailableSong(error) || Throttle.isAgeGated(error))return false
        if(aaVpnRecovery715?.isActive==true)return false
        val state=core.vpnConnectionStateManager.state.value.status
        if(state!=com.windscribe.vpn.backend.VPNState.Status.Connected &&
            state!=com.windscribe.vpn.backend.VPNState.Status.Disconnected)return false
        val now=SystemClock.elapsedRealtime()
        if(lastVpnRecovery715?.let{now-it<120_000L}==true)return false
        lastVpnRecovery715=now
        val generation=playGeneration715
        val index=activePlayer.currentMediaItemIndex
        val position=activePlayer.currentPosition
        fun stillWanted()=generation==playGeneration715 && carActive704 && !isCasting &&
            activePlayer.playWhenReady && activePlayer.playbackState==STATE_IDLE &&
            activePlayer.currentMediaItem?.mediaId==id && activePlayer.currentMediaItemIndex==index
        quietRetryJob?.cancel()
        com.dd3boh.outertune.polaris.PolarisErrorReport.record(
            "AA715 VPN refresh start state="+state+" route="+route.healthy.value+
                " catalogue="+route.catalogReady709.value+" error="+Recovery.what(error))
        aaVpnRecovery715=scope.launch {
            var verified=false
            try {
                // Media3 reports onPlayerError immediately before transitioning to IDLE.
                delay(100L)
                if(!stillWanted() || !vpnWanted714(core))return@launch
                verified=refreshVpn715(core)
            }catch(e:CancellationException){throw e}
            catch(e:Exception){
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 VPN refresh exception="+e.javaClass.simpleName)
            }
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 VPN refresh verified="+verified)
            if(!stillWanted())return@launch
            if(!verified || !vpnWanted714(core)){
                // Do not try the stream over an unverified route or skip the whole queue.
                stopOnError()
                return@launch
            }
            streamAddresses.playerFailedOn(id)
            // Preserve the current queue and its position. No UI launch or AA replug.
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 retry same online item position="+position)
            activePlayer.prepare()
            if(::mediaSession.isInitialized)
                mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"VPN refresh 715",true)
        }
        return true
    }

    private suspend fun refreshVpn715(core:com.windscribe.vpn.Windscribe):Boolean {
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        if(!vpnWanted714(core))return false
        route.invalidate715()
        core.autoConnectionManager.reset()
        val connected=kotlinx.coroutines.withTimeoutOrNull(40_000L) {
            core.autoConnectionManager.connectInForeground(com.windscribe.vpn.backend.utils.ConnectSource.User)
        }==true
        if(!connected || !vpnWanted714(core))return false
        return kotlinx.coroutines.withTimeoutOrNull(25_000L) {
            repeat(3){
                if(!vpnWanted714(core))return@withTimeoutOrNull false
                if(route.verifyFresh715(core))return@withTimeoutOrNull true
                delay(1_000L)
            }
            false
        }==true
    }

    // A dual-account play request can fail before reaching ExoPlayer at all.
    // Only retry that explicit request if the catalogue is also unhealthy.
    internal suspend fun recoverBrowseVpn715():Boolean {
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        if(!carActive704 || route.catalogReady709.value || !isNetworkConnected.value ||
            aaVpnRecovery715?.isActive==true || updateVpnJob714?.isActive==true ||
            (activePlayer.isPlaying && !PolarisRadioSession.isRadio(activePlayer.currentMediaItem)))return false
        val core=applicationContext as? com.windscribe.vpn.Windscribe ?:return false
        if(!vpnWanted714(core) || core.preference.sessionHash.isNullOrBlank() ||
            !core.userRepository.get().accountStatusOkay())return false
        val state=core.vpnConnectionStateManager.state.value.status
        if(state!=com.windscribe.vpn.backend.VPNState.Status.Connected &&
            state!=com.windscribe.vpn.backend.VPNState.Status.Disconnected)return false
        val now=SystemClock.elapsedRealtime()
        if(lastVpnRecovery715?.let{now-it<120_000L}==true)return false
        lastVpnRecovery715=now
        var ok=false
        val job=scope.launch {
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 browse VPN refresh start")
            ok=try{refreshVpn715(core)}catch(e:CancellationException){throw e}
                catch(e:Exception){false}
            com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 browse VPN refresh verified="+ok)
            if(ok && ::mediaSession.isInitialized)
                mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"browse VPN refresh 715",true)
        }
        aaVpnRecovery715=job
        job.join()
        return ok
    }

    internal var vpnRefreshLabel715="선택한 VPN 서버 재연결"
        private set
    private fun refreshSettings715(){
        if(::mediaSession.isInitialized){
            runCatching{mediaSession.notifyChildrenChanged(AaRoutes705.SETTINGS,5,null)}
            runCatching{mediaSession.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,5,null)}
        }
    }
    internal fun manualVpnRefresh715(){
        scope.launch {
            if(aaVpnRecovery715?.isActive==true || updateVpnJob714?.isActive==true){
                vpnRefreshLabel715="이미 VPN 복구 중"
                refreshSettings715()
                return@launch
            }
            val core=applicationContext as? com.windscribe.vpn.Windscribe
            if(core==null || !vpnWanted714(core) || core.preference.sessionHash.isNullOrBlank() ||
                !core.userRepository.get().accountStatusOkay()){
                vpnRefreshLabel715="VPN 설정 또는 연결 권한 확인"
                refreshSettings715()
                return@launch
            }
            val state=core.vpnConnectionStateManager.state.value.status
            if(state!=com.windscribe.vpn.backend.VPNState.Status.Connected &&
                state!=com.windscribe.vpn.backend.VPNState.Status.Disconnected){
                vpnRefreshLabel715="VPN 연결 진행 중"
                refreshSettings715()
                return@launch
            }
            if(lastVpnRecovery715?.let{SystemClock.elapsedRealtime()-it<5_000L}==true){
                vpnRefreshLabel715="잠시 후 다시 선택하세요"
                refreshSettings715()
                return@launch
            }
            lastVpnRecovery715=SystemClock.elapsedRealtime()
            aaVpnRecovery715=scope.launch {
                vpnRefreshLabel715="서버 갱신 중"
                refreshSettings715()
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 manual VPN refresh start")
                val ok=try{refreshVpn715(core)}catch(e:CancellationException){throw e}
                    catch(e:Exception){false}
                vpnRefreshLabel715=if(ok)"VPN 갱신 완료" else "VPN 갱신 실패 · 다시 선택"
                com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA715 manual VPN refresh verified="+ok)
                if(ok && ::mediaSession.isInitialized)
                    mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"manual VPN refresh 715",true)
                refreshSettings715()
            }
        }
    }

    private var updateVpnJob714:Job?=null''')
edit(p,"        if (NetworkRetryPolicy.waitsForNetwork(!isNetworkConnected.value, error.errorCode, causeCode, localSong)) {",'''        if(failedId!=null && recoverOnlineVpn715(failedId,error,localSong))return
        if (NetworkRetryPolicy.waitsForNetwork(!isNetworkConnected.value, error.errorCode, causeCode, localSong)) {''')
edit(p,"    override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {",'''    override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
        if(!playWhenReady)playGeneration715++''')
edit(p,"    override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {",'''    override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
        playGeneration715++''')
edit(p,"                updateVpnJob714?.isActive==true)return@launch",'''                updateVpnJob714?.isActive==true || aaVpnRecovery715?.isActive==true)return@launch''')
p=host/"playback/MediaLibrarySessionCallback.kt"
edit(p,"CarSearch.page(BassChoice710.levels.map { bassChoice710(it,actions) },page,pageSize)",
    "CarSearch.page(BassChoice710.levels.map { bassChoice710(it,actions) }+vpnRefreshItem715(),page,pageSize)")
edit(p,"    private fun bassRoot710():MediaItem {",'''    private fun vpnRefreshItem715():MediaItem =
        MediaItem.Builder().setMediaId("polaris:settings:715:vpn-refresh")
            .setMediaMetadata(MediaMetadata.Builder().setTitle("VPN 수동 갱신")
                .setSubtitle(service.vpnRefreshLabel715)
                .setArtworkUri(drawableUri(R.drawable.auto_settings))
                .setIsBrowsable(false).setIsPlayable(true)
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM))
                .build()).build()

    private fun bassRoot710():MediaItem {''')
edit(p,"library.notifyChildrenChanged(AaRoutes705.SETTINGS,4,null)","library.notifyChildrenChanged(AaRoutes705.SETTINGS,5,null)")
edit(p,"library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,4,null)","library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,5,null)")
edit(p,"        if(mediaId==BassChoice710.ROOT)return@future LibraryResult.ofItem(bassRoot710(),null)",'''        if(mediaId=="polaris:settings:715:vpn-refresh")return@future LibraryResult.ofItem(vpnRefreshItem715(),null)
        if(mediaId==BassChoice710.ROOT)return@future LibraryResult.ofItem(bassRoot710(),null)''')
edit(p,"        val bass712=request?.mediaId?.let{BassChoice710.choice(it)}",'''        if(request?.mediaId=="polaris:settings:715:vpn-refresh"){
            if(AaRoutes705.carPackage(controller.packageName))service.manualVpnRefresh715()
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("VPN refresh; leave playback unchanged"))
        }
        val bass712=request?.mediaId?.let{BassChoice710.choice(it)}''')
# Re-resolve a failed dual-account selection once, not a side-effecting search or radio request.
edit(p,"    override fun onSetMediaItems(",'''    private var requestGeneration715=0L

    override fun onSetMediaItems(''')
edit(p,"        val request = mediaItems.firstOrNull()","        val request = mediaItems.firstOrNull()\n        val generation715=++requestGeneration715")
edit(p,"        val resolved = scope.future { request?.let { resolvePlayRequest(it, startPositionMs) } }",'''        val resolved = scope.future {
            val result=request?.let { resolvePlayRequest(it,startPositionMs) }
            if(result!=null || request==null || !request.mediaId.startsWith("dual7/") ||
                !AaRoutes705.carPackage(controller.packageName) || generation715!=requestGeneration715)
                return@future result
            if(!service.recoverBrowseVpn715() || generation715!=requestGeneration715)return@future null
            val picked=app.polaris.dualaccount.DualCarCatalog.queue(context,request.mediaId) ?:return@future null
            if(generation715!=requestGeneration715)return@future null
            PolarisErrorReport.record("AA715 retry same browse item")
            startExternalQueue(picked.first.map { it.toMediaItem() },picked.second,startPositionMs,"Polaris 7 듀얼 계정")
        }''')
print("PASS 7.15 exact-source patches: bounded online recovery, same item retry and Home Settings VPN refresh")
