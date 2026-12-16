#!/usr/bin/env python3
"""7.19: user-authorized AA launch of the real MainActivity; no new VPN or audio engine."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
h=root/"app/src/main/java/com/dd3boh/outertune"
def edit(p,a,b):
    s=p.read_text()
    assert s.count(a)==1,(str(p),a[:100],s.count(a))
    p.write_text(s.replace(a,b,1))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100718","versionCode = 100719")
edit(g,'versionName = "7.18"','versionName = "7.19"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.18","Polaris 7.19")
    if s!=t:p.write_text(t)
p=root/"app/src/main/AndroidManifest.xml"
edit(p,'    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />','''    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <!-- User-authorized automatic launch of the normal phone UI during Android Auto. -->
    <uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW" />''')
(h/"polaris/AaForeground719.kt").write_text('''package com.dd3boh.outertune.polaris

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import com.dd3boh.outertune.MainActivity
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID

/** All lifecycle entry points run on the application's main thread. No overlay window or wake lock. */
internal object AaForeground719 {
    const val ACTION="com.dd3boh.outertune.polaris.AA_FOREGROUND_719"
    private const val EXTRA="polaris_aa_session_719"
    private val current=MutableStateFlow<String?>(null)
    val session=current.asStateFlow()
    var visible=false
        private set
    private fun note(s:String)=PolarisErrorReport.record("AA719 activity "+s)
    fun permission(ctx:Context)=Settings.canDrawOverlays(ctx)
    fun openPermission(ctx:Context){
        val intent=Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+ctx.packageName))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        runCatching{ctx.startActivity(intent)}.onFailure{
            runCatching{ctx.startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))}
        }
    }
    fun sync(ctx:Context,active:Boolean){
        if(!active){
            if(current.value!=null){current.value=null;note("session ended")}
            return
        }
        if(current.value!=null)return
        val token=UUID.randomUUID().toString()
        current.value=token
        if(visible){note("already foreground");return}
        if(!permission(ctx)){note("permission missing; manual app open required");return}
        val keyguard=ctx.getSystemService(android.app.KeyguardManager::class.java)
        note("launch requested locked="+(keyguard?.isKeyguardLocked==true))
        try{
            ctx.startActivity(Intent(ctx,MainActivity::class.java)
                .setAction(ACTION).putExtra(EXTRA,token)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        }catch(e:Exception){
            note("launch refused "+e.javaClass.simpleName)
        }
    }
    fun token(intent:Intent?):String?{
        if(intent?.action!=ACTION)return null
        val supplied=intent.getStringExtra(EXTRA)
        return supplied?.takeIf{it==current.value}
    }
    fun visibility(value:Boolean){
        visible=value
        if(current.value!=null)note(if(value)"onResume" else "onPause")
    }
}
''')
p=h/"MainActivity.kt"
edit(p,'    private fun handleOpenPoll(intent: Intent?) {','''    private var aaToken719:String?=null
    private var aaPhoneReady719:String?=null
    private var aaCover719:android.widget.FrameLayout?=null

    private fun removeAaCover719(){
        aaCover719?.let{(it.parent as? android.view.ViewGroup)?.removeView(it)}
        aaCover719=null
    }

    // A normal Activity content view, not TYPE_APPLICATION_OVERLAY.
    // The real Compose content remains mounted underneath so it runs the normal startup path.
    private fun showAaCover719(){
        if(aaToken719==null || aaToken719!=AaForeground719.session.value || aaCover719!=null)return
        val density=resources.displayMetrics.density
        fun dp(value:Int)=(value*density).toInt()
        val panel=android.widget.FrameLayout(this).apply{
            setBackgroundColor(android.graphics.Color.rgb(18,22,25))
            isClickable=true
            isFocusable=true
        }
        val stack=android.widget.LinearLayout(this).apply{
            orientation=android.widget.LinearLayout.VERTICAL
            gravity=android.view.Gravity.CENTER
            setPadding(dp(24),dp(24),dp(24),dp(24))
        }
        fun label(value:String,size:Float,color:Int)=android.widget.TextView(this).apply{
            text=value;textSize=size;setTextColor(color);gravity=android.view.Gravity.CENTER
            setPadding(0,dp(10),0,dp(10))
        }
        stack.addView(label("POLARIS",30f,android.graphics.Color.WHITE))
        stack.addView(label("Android Auto 연결됨",21f,android.graphics.Color.rgb(99,198,190)))
        stack.addView(label("차량에서 이용해 주세요.",15f,android.graphics.Color.LTGRAY))
        stack.addView(android.widget.Button(this).apply{
            text="휴대폰에서 열기"
            setOnClickListener{
                aaToken719=null
                removeAaCover719()
                PolarisErrorReport.record("AA719 activity phone UI selected")
            }
        })
        panel.addView(stack,android.widget.FrameLayout.LayoutParams(-1,-2,android.view.Gravity.CENTER))
        addContentView(panel,android.view.ViewGroup.LayoutParams(-1,-1))
        aaCover719=panel
    }

    private fun notifyAaPhoneReady719(){
        val token=AaForeground719.session.value?:return
        if(!AaForeground719.visible||aaPhoneReady719==token)return
        aaPhoneReady719=token
        lifecycleScope.launch{
            // Wait for the existing content and controller startup; acknowledge real resume,
            // not just a startActivity call accepted by ActivityTaskManager.
            delay(1200)
            repeat(6){
                if(!AaForeground719.visible||AaForeground719.session.value!=token){
                    if(aaPhoneReady719==token)aaPhoneReady719=null
                    return@launch
                }
                val service=MusicService.alive()
                if(service!=null){
                    service.phoneActivityReady719()
                    return@launch
                }
                delay(500)
            }
            aaPhoneReady719=null
            PolarisErrorReport.record("AA719 activity controller not ready")
        }
    }

    private fun handleOpenPoll(intent: Intent?) {''')
edit(p,'        setIntent(intent)\n        handleOpenPoll(intent)','''        setIntent(intent)
        val autoToken=AaForeground719.token(intent)
        if(autoToken!=null){
            aaToken719=autoToken
            showAaCover719()
            notifyAaPhoneReady719()
            return
        }
        aaToken719=null
        removeAaCover719()
        handleOpenPoll(intent)''')
edit(p,'        super.onResume()\n        PhoneBatterySaver.read(this)','''        super.onResume()
        AaForeground719.visibility(true)
        showAaCover719()
        notifyAaPhoneReady719()
        PhoneBatterySaver.read(this)''')
edit(p,'    // What Android keeps of the app when it is left:','''    override fun onPause(){
        AaForeground719.visibility(false)
        super.onPause()
    }

    // What Android keeps of the app when it is left:''')
edit(p,'        super.onCreate(savedInstanceState)\n        // Debug builds only:','''        super.onCreate(savedInstanceState)
        aaToken719=AaForeground719.token(intent)
        lifecycleScope.launch{
            AaForeground719.session.collectLatest{token->
                if(token==null){
                    aaPhoneReady719=null
                    if(aaToken719!=null){
                        aaToken719=null
                        removeAaCover719()
                        // Return the auto-opened task to background, never stop MusicService.
                        if(AaForeground719.visible)moveTaskToBack(true)
                    }
                }else notifyAaPhoneReady719()
            }
        }
        onBackPressedDispatcher.addCallback(this,object:androidx.activity.OnBackPressedCallback(true){
            override fun handleOnBackPressed(){
                if(aaCover719!=null){
                    aaToken719=null
                    removeAaCover719()
                    moveTaskToBack(true)
                }else{
                    isEnabled=false
                    try{onBackPressedDispatcher.onBackPressed()}finally{isEnabled=true}
                }
            }
        })
        // Debug builds only:''')
# Existing settings menu grants the Android special access through its own visible UI.
p=h/"ui/screens/settings/SettingsScreen.kt"
edit(p,'        }) { Text("Windscribe VPN") }','''        }) { Text("Windscribe VPN") }
        androidx.compose.material3.TextButton(onClick={
            com.dd3boh.outertune.polaris.AaForeground719.openPermission(vpnContext)
        }){Text("AA 자동 실행 권한 설정")}
        Text("다른 앱 위에 표시 허용 시 AA 연결 때 실제 Polaris 화면을 한 번 엽니다.",
            modifier=Modifier.padding(horizontal=16.dp))''')
# Keep B's network observation as fallback; C is independent of VPN readiness.
p=h/"playback/MusicService.kt"
edit(p,'    internal fun aaCatalogueAllowed718()=!carActive704 || aaReady718','''    internal fun aaCatalogueAllowed718()=!carActive704 || aaReady718 ||
        com.dd3boh.outertune.polaris.AaForeground719.visible
    internal fun phoneActivityReady719(){
        if(!carActive704)return
        val route=com.dd3boh.outertune.polaris.PolarisRouteIpProbe
        com.dd3boh.outertune.polaris.PolarisErrorReport.record(
            "AA719 real Activity ready route="+route.healthy.value+" catalog="+route.catalogReady709.value)
        ensureUpdateVpn711("AA719 real Activity")
        if(::mediaSession.isInitialized&&route.healthy.value&&!route.catalogReady709.value)
            mediaLibrarySessionCallback.scheduleLanding709(mediaSession,"AA719 real Activity",true)
    }''')
edit(p,'    private fun syncAa718(){\n        if(!carActive704){','''    private fun syncAa718(){
        com.dd3boh.outertune.polaris.AaForeground719.sync(this,carActive704)
        if(!carActive704){''')
edit(p,'    override fun onDestroy() {\n        aaModeJob718?.cancel()','''    override fun onDestroy() {
        com.dd3boh.outertune.polaris.AaForeground719.sync(this,false)
        aaModeJob718?.cancel()''')
print("PASS 7.19 actual MainActivity launch; user permission, one launch per session, normal lifecycle, existing VPN/EQ untouched")
