package app.polaris.dualaccount

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.*
import com.zionhuang.innertube.PolarisDualLibrary
import kotlinx.coroutines.*
import org.json.JSONObject
import org.json.JSONTokener

class RepusyLogin : LoginActivity(Slot.REPUSY)
class ParanLogin : LoginActivity(Slot.PARAN)

internal object LoginRoute {
    const val CHANNEL_MODE="channel_mode"
    fun channelDataId(raw:String?)=raw?.substringBefore("||")?.trim()?.takeIf{it.isNotBlank()&&it!="null"}
    fun isMusic(scheme:String?,host:String?) = scheme=="https" && host=="music.youtube.com"
    fun isAppLink(scheme:String?) = scheme?.lowercase() in setOf("intent","market","android-app")
    // Navigation is not authentication: allow normal HTTPS redirects, while
    // capture remains restricted to the exact YouTube Music HTTPS origin.
    fun allowsHttps(scheme:String?,host:String?) =
        scheme.equals("https",ignoreCase=true) && !host.isNullOrBlank()
    fun diagnosticHost(host:String?):String =
        host?.lowercase()?.takeIf { it.length<=253 && it.matches(Regex("[a-z0-9.-]+")) } ?: "(none)"
}
open class LoginActivity(private val slot: Slot) : Activity() {
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.Main)
    private lateinit var web:WebView
    private lateinit var status:TextView
    private lateinit var address:TextView
    private lateinit var save:Button
    private lateinit var loadingBar:ProgressBar
    private var checking=false
    private var autoAttempted=false
    private var appLinksTaken=0
    private var pageGeneration=0
    private var pending:Job?=null
    private var finished=false
    private val channelMode get()=intent.getBooleanExtra(LoginRoute.CHANNEL_MODE,false)
    private fun isMusic(url:String?):Boolean = runCatching {
        val u=Uri.parse(url.orEmpty()); LoginRoute.isMusic(u.scheme,u.host)
    }.getOrDefault(false)
    private fun record(event:String)=LoginDiagnostics.add(this,slot,event)
    private fun safeHost(url:String?):String {
        val u=runCatching{Uri.parse(url.orEmpty())}.getOrNull()
        return LoginRoute.diagnosticHost(u?.host)
    }
    private fun updatePage(url:String?,event:String) {
        val scheme=runCatching{Uri.parse(url.orEmpty()).scheme}.getOrNull()
        address.text=if(url==null)"페이지 준비 중" else (if(scheme=="https")"HTTPS: " else "페이지: ")+safeHost(url)
        record(event+" host="+safeHost(url))
        if(!isMusic(url)){
            autoAttempted=false
            pending?.cancel()
            if(!checking){status.text=slot.label+" — Google 로그인 및 본인 확인";save.isEnabled=false}
            return
        }
        if(!checking && !finished){
            save.isEnabled=true
            status.text=if(channelMode)"프로필에서 원하는 채널 선택 후 저장하세요." else "YouTube Music 도착 — 로그인 확인 중"
            if(!channelMode)scheduleCapture()
        }
    }
    private fun scheduleCapture(){
        if(channelMode||checking||finished||autoAttempted||pending?.isActive==true)return
        pending=scope.launch {
            // History may arrive before cookies and page configuration; allow the
            // original sign-in to finish. No forced redirect or authentication bypass.
            repeat(12){
                delay(700)
                if(!isMusic(web.url)||finished||checking)return@launch
                if(hasSession()){
                    autoAttempted=true
                    capture(false)
                    return@launch
                }
            }
            if(isMusic(web.url)&&!checking)status.text="로그인 쿠키 확인 안 됨 — 로그인 상태를 확인하세요."
            record("music session not ready")
        }
    }
    private fun hasSession():Boolean = runCatching{
        CookieManager.getInstance().getCookie("https://music.youtube.com/").orEmpty()
            .split(';').any{it.trim().startsWith("SAPISID=")}
    }.getOrDefault(false)

    override fun onCreate(state:Bundle?) {
        super.onCreate(state)
        val layout=LinearLayout(this).apply{ orientation=LinearLayout.VERTICAL }
        status=TextView(this).apply{ text=slot.label+(if(channelMode)" — 기존 로그인으로 채널 선택" else " — Google 로그인");setPadding(12,8,12,6) }
        address=TextView(this).apply{ text="페이지 준비 중";setPadding(12,0,12,4);textSize=12f }
        layout.addView(status)
        layout.addView(address)
        val controls=LinearLayout(this)
        save=Button(this).apply{ text=if(channelMode)"선택 채널 저장" else "계정 저장";isEnabled=false;setOnClickListener{capture(true)} }
        controls.addView(save,LinearLayout.LayoutParams(0,-2,1f))
        controls.addView(Button(this).apply{text="Music 이동";setOnClickListener{
            if(!checking){record("manual music navigation");web.loadUrl("https://music.youtube.com/")}
        }},LinearLayout.LayoutParams(0,-2,1f))
        controls.addView(Button(this).apply{ text="진단";setOnClickListener{showDiagnostics()} },LinearLayout.LayoutParams(0,-2,1f))
        layout.addView(controls)
        if(channelMode){
            layout.addView(TextView(this).apply{
                text="Music 프로필 메뉴에서 계정 전환 → 원하는 채널 선택 → 선택 채널 저장. 필요하면 아래 공식 채널 선택기를 사용하세요."
                setPadding(12,4,12,4)
            })
            layout.addView(Button(this).apply{
                text="YouTube 공식 채널 선택기"
                setOnClickListener{if(!checking){record("channel picker opened");web.loadUrl("https://www.youtube.com/channel_switcher")}}
            })
        }
        loadingBar=ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal)
        layout.addView(loadingBar,LinearLayout.LayoutParams(-1,6))
        web=WebView(this).apply{
            settings.javaScriptEnabled=true
            settings.domStorageEnabled=true
            settings.allowFileAccess=false
            settings.allowContentAccess=false
            settings.mixedContentMode=android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            importantForAutofill=View.IMPORTANT_FOR_AUTOFILL_YES
            CookieManager.getInstance().setAcceptCookie(true)
            CookieManager.getInstance().setAcceptThirdPartyCookies(this,true)
            webChromeClient=object:WebChromeClient(){
                override fun onProgressChanged(view:WebView,newProgress:Int){
                    this@LoginActivity.loadingBar.progress=newProgress
                    this@LoginActivity.loadingBar.visibility=if(newProgress==100) View.GONE else View.VISIBLE
                }
            }
            webViewClient=object:WebViewClient(){
                override fun shouldOverrideUrlLoading(view:WebView,req:WebResourceRequest):Boolean {
                    // As in InterTune: do not interfere with Google's internal frame navigation.
                    if(!req.isForMainFrame)return false
                    val u=req.url
                    if(LoginRoute.isAppLink(u.scheme)){
                        if(appLinksTaken++<2){
                            record("app link redirected to Music")
                            view.loadUrl("https://music.youtube.com/")
                        }else record("app link ignored")
                        return true
                    }
                    if(LoginRoute.allowsHttps(u.scheme,u.host)){
                        record("https navigation allowed host="+LoginRoute.diagnosticHost(u.host))
                        return false
                    }
                    record("non-HTTPS navigation blocked host="+LoginRoute.diagnosticHost(u.host))
                    status.text="HTTPS 이외의 페이지 이동 제한 — 진단 기록 확인"
                    return true
                }
                override fun onPageStarted(view:WebView,url:String?,favicon:android.graphics.Bitmap?){
                    pageGeneration++
                    pending?.cancel()
                    record("started host="+safeHost(url))
                }
                override fun doUpdateVisitedHistory(view:WebView,url:String?,isReload:Boolean){
                    updatePage(view.url?:url,"history")
                }
                override fun onPageFinished(view:WebView,url:String?){
                    updatePage(view.url?:url,"finished")
                }
                override fun onReceivedError(view:WebView,request:WebResourceRequest,error:WebResourceError){
                    if(request.isForMainFrame){
                        record("page error code="+error.errorCode+" host="+safeHost(request.url.toString()))
                        status.text="페이지 로딩 오류 "+error.errorCode+" — 진단 확인"
                    }
                }
                override fun onReceivedHttpError(view:WebView,request:WebResourceRequest,response:WebResourceResponse){
                    if(request.isForMainFrame){
                        record("http status="+response.statusCode+" host="+safeHost(request.url.toString()))
                        status.text="HTTP 오류 "+response.statusCode+" — 진단 확인"
                    }
                }
                override fun onReceivedSslError(view:WebView,handler:android.webkit.SslErrorHandler,error:android.net.http.SslError){
                    record("TLS error code="+error.primaryError)
                    handler.cancel()
                    status.text="보안 연결 오류 — 연결 중단"
                }
            }
        }
        layout.addView(web,LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,0,1f))
        setContentView(layout)
        record("open 0.6 mode="+(if(channelMode)"channel" else "login")+" WebView "+(WebView.getCurrentWebViewPackage()?.versionName ?: "unknown"))
        if(state!=null&&web.restoreState(state)!=null){
            record("restored browser history")
        }else if(channelMode){
            // Keep both the WebView cookie jar and encrypted account file intact.
            record("channel mode existing cookies retained")
            web.loadUrl("https://music.youtube.com/")
        }else{
            // Only this slot's isolated WebView is reset. Stored credentials and
            // the other slot remain untouched until a new identity is verified.
            CookieManager.getInstance().removeAllCookies{
                if(isFinishing||isDestroyed)return@removeAllCookies
                record("slot web cookies reset")
                web.loadUrl("https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fmusic.youtube.com")
            }
        }
    }

    private fun capture(manual:Boolean) {
        if(checking||finished)return
        if(!isMusic(web.url)){status.text="YouTube Music 페이지에서 저장하세요.";return}
        if(!hasSession()){
            status.text="로그인 세션을 확인하지 못했습니다."
            record("capture no session")
            return
        }
        checking=true
        save.isEnabled=false
        status.text="계정 확인 중…"
        val generation=pageGeneration
        record(if(manual)"manual verify" else "auto verify")
        // No bridge on Google login pages. No credentials read from password/2FA forms.
        web.evaluateJavascript("(function(){var c=(window.yt&&window.yt.config_)||{};var g=window.ytcfg;return JSON.stringify({visitor:c.VISITOR_DATA||(g&&g.get('VISITOR_DATA'))||null,data:c.DATASYNC_ID||(g&&g.get('DATASYNC_ID'))||null});})()"){ raw ->
            if(!isMusic(web.url)||generation!=pageGeneration||isDestroyed){
                checking=false
                record("capture cancelled page changed")
                if(!isDestroyed)updatePage(web.url,"capture reset")
                return@evaluateJavascript
            }
            val cookie=CookieManager.getInstance().getCookie("https://music.youtube.com/").orEmpty()
            if(!cookie.split(';').any{it.trim().startsWith("SAPISID=")}){
                checking=false;save.isEnabled=true;status.text="로그인 세션 없음";record("cookie disappeared")
                return@evaluateJavascript
            }
            val meta=runCatching{JSONObject(JSONTokener(raw).nextValue() as String)}.getOrDefault(JSONObject())
            fun v(k:String)=meta.optString(k,"").takeIf{it.isNotBlank()&&it!="null"}
            // Match upstream InterTune: the first DATASYNC_ID component names
            // the active channel. Previously the second component could be used.
            val id=LoginRoute.channelDataId(v("data"))
            val visitor=v("visitor")
            if(channelMode && id==null){
                checking=false;save.isEnabled=true
                status.text="채널 식별값이 아직 없습니다. Music 페이지 로딩 후 다시 저장하세요."
                record("channel capture missing dataId")
                return@evaluateJavascript
            }
            record("metadata visitor="+(visitor!=null)+" dataId="+(id!=null))
            scope.launch {
                try {
                    val account=withContext(Dispatchers.IO){
                        val client=PolarisDualLibrary(cookie,visitor,id)
                        try{
                            val info=withTimeout(20000){client.accountInfo().getOrThrow()}
                            val a=Account(cookie,visitor,id,info.name,info.email,info.channelHandle)
                            require(a.hasIdentity()){"identity unavailable"}
                            a
                        }finally{client.close()}
                    }
                    if(generation!=pageGeneration||!isMusic(web.url)){
                        status.text="페이지가 변경되었습니다. 계정을 다시 확인하세요."
                        record("verification discarded page changed")
                        return@launch
                    }
                    if(channelMode){
                        val old=withContext(Dispatchers.IO){AccountStore.read(this@LoginActivity,slot)}
                        record("channel verified sameIdentity="+(old?.identity()==account.identity())+" sameDataId="+(old?.dataId==account.dataId))
                        if(!confirmChannel(account)){
                            status.text="기존 저장 계정 유지 — 채널을 다시 선택할 수 있습니다."
                            record("channel save cancelled")
                            return@launch
                        }
                        if(generation!=pageGeneration||!isMusic(web.url)){
                            status.text="페이지가 변경되었습니다. 다시 확인하세요."
                            record("channel save discarded page changed")
                            return@launch
                        }
                    }
                    withContext(Dispatchers.IO){AccountStore.save(this@LoginActivity,slot,account)}
                    CookieManager.getInstance().flush()
                    finished=true
                    record("verified and saved")
                    status.text="저장 완료: "+account.name
                    Toast.makeText(this@LoginActivity,"계정 저장 완료",Toast.LENGTH_SHORT).show()
                    finish()
                }catch(e:TimeoutCancellationException){
                    status.text="계정 API 확인 시간 초과 — 다시 저장하거나 진단 확인"
                    record("verify timeout")
                }catch(e:CancellationException){throw e}catch(e:Exception){
                    status.text="계정 확인 실패: "+e.javaClass.simpleName
                    record("verify error "+e.javaClass.simpleName)
                }finally{
                    checking=false
                    if(!finished&&!isDestroyed)save.isEnabled=isMusic(web.url)
                }
            }
        }
    }

    private suspend fun confirmChannel(account:Account):Boolean {
        val decision=CompletableDeferred<Boolean>()
        val dialog=AlertDialog.Builder(this)
            .setTitle("저장할 채널 확인")
            .setMessage(account.name+"\n"+(account.handle?:account.email.orEmpty())+"\n\n원하는 채널이 맞을 때만 저장하세요.")
            .setNegativeButton("취소"){_,_->decision.complete(false)}
            .setPositiveButton("저장"){_,_->decision.complete(true)}
            .setOnCancelListener{decision.complete(false)}.create()
        dialog.show()
        return try{decision.await()}finally{dialog.dismiss()}
    }

    private fun showDiagnostics(){
        val report=LoginDiagnostics.read(this,slot)
        AlertDialog.Builder(this).setTitle(slot.label+" 로그인 진단")
            .setMessage(report.ifBlank{"기록 없음"})
            .setNegativeButton("닫기",null)
            .setPositiveButton("복사"){_,_->
                (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager)
                    .setPrimaryClip(ClipData.newPlainText("Polaris Login",report))
            }.show()
    }
    override fun onSaveInstanceState(out:Bundle){super.onSaveInstanceState(out);if(::web.isInitialized)web.saveState(out)}
    override fun onResume(){super.onResume();if(::web.isInitialized){web.onResume();if(isMusic(web.url))scheduleCapture()}}
    override fun onPause(){if(::web.isInitialized)web.onPause();super.onPause()}
    override fun onDestroy(){scope.cancel();if(::web.isInitialized){web.stopLoading();web.destroy()};super.onDestroy()}
}
