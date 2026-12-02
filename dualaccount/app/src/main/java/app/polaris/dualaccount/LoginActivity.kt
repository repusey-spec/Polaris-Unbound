package app.polaris.dualaccount

import android.app.Activity
import android.os.Bundle
import android.net.Uri
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.*
import com.zionhuang.innertube.PolarisDualLibrary
import kotlinx.coroutines.*
import org.json.JSONObject
import org.json.JSONTokener

class RepusyLogin : LoginActivity(Slot.REPUSY)
class ParanLogin : LoginActivity(Slot.PARAN)

open class LoginActivity(private val slot: Slot) : Activity() {
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.Main)
    private lateinit var web:WebView
    private lateinit var status:TextView
    private lateinit var save:Button
    private fun isMusic(url:String?):Boolean = runCatching {
        val u=Uri.parse(url.orEmpty()); u.scheme=="https" && u.host=="music.youtube.com"
    }.getOrDefault(false)
    override fun onCreate(state:Bundle?) {
        super.onCreate(state)
        val layout=LinearLayout(this).apply{ orientation=LinearLayout.VERTICAL }
        status=TextView(this).apply{ text=slot.label+" 계정 — Google 페이지에서 직접 로그인 후 저장";setPadding(12,12,12,12) }
        layout.addView(status)
        save=Button(this).apply{ text="이 계정 확인 및 저장";setOnClickListener{ capture() } }
        layout.addView(save)
        layout.addView(Button(this).apply{ text="YouTube Music으로 이동";setOnClickListener{web.loadUrl("https://music.youtube.com/")} })
        web=WebView(this).apply{
            settings.javaScriptEnabled=true
            settings.domStorageEnabled=true
            settings.allowFileAccess=false
            settings.allowContentAccess=false
            settings.mixedContentMode=android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            CookieManager.getInstance().setAcceptCookie(true)
            CookieManager.getInstance().setAcceptThirdPartyCookies(this,true)
            webViewClient=object:WebViewClient(){
                override fun shouldOverrideUrlLoading(view:WebView,req:WebResourceRequest):Boolean {
                    val u=req.url
                    return u.scheme!="https" || u.host !in setOf("music.youtube.com","accounts.google.com","www.youtube.com","www.google.com","myaccount.google.com")
                }
            }
        }
        layout.addView(web,LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,0,1f))
        setContentView(layout)
        web.loadUrl("https://accounts.google.com/ServiceLogin?continue=https%3A%2F%2Fmusic.youtube.com")
    }
    private fun capture() {
        if(!isMusic(web.url)){status.text="YouTube Music 페이지에서 저장하세요.";return}
        save.isEnabled=false
        status.text="계정 확인 중…"
        // No JS bridge and no injected code on Google's sign-in page. Read only the
        // account metadata on the user's own YouTube Music session, as InterTune does.
        web.evaluateJavascript("(function(){var c=(window.yt&&window.yt.config_)||{};var g=window.ytcfg;return JSON.stringify({visitor:c.VISITOR_DATA||(g&&g.get('VISITOR_DATA'))||null,data:c.DATASYNC_ID||(g&&g.get('DATASYNC_ID'))||null});})()"){ raw ->
            if(!isMusic(web.url)){status.text="페이지가 변경되었습니다.";save.isEnabled=true;return@evaluateJavascript}
            val cookie=CookieManager.getInstance().getCookie("https://music.youtube.com/").orEmpty()
            if(!cookie.split(';').any{it.trim().startsWith("SAPISID=")}){
                status.text="로그인 세션을 확인하지 못했습니다. Google 로그인을 완료하세요.";save.isEnabled=true;return@evaluateJavascript
            }
            val meta=runCatching { JSONObject(JSONTokener(raw).nextValue() as String) }.getOrDefault(JSONObject())
            fun v(k:String)=meta.optString(k,"").takeIf{it.isNotBlank()&&it!="null"}
            val id=v("data")?.let{if(!it.contains("||"))it else if(it.endsWith("||"))it.substringBefore("||") else it.substringAfter("||")}
            val visitor=v("visitor")
            scope.launch {
                try {
                    val account=withContext(Dispatchers.IO){
                        val client=PolarisDualLibrary(cookie,visitor,id)
                        try{
                            val info=withTimeout(20000){client.accountInfo().getOrThrow()}
                            val a=Account(cookie,visitor,id,info.name,info.email,info.channelHandle)
                            require(a.hasIdentity()){"identity unavailable"}
                            AccountStore.save(this@LoginActivity,slot,a)
                            a
                        }finally{client.close()}
                    }
                    CookieManager.getInstance().flush()
                    status.text="저장 완료: "+account.name
                    Toast.makeText(this@LoginActivity,"계정 저장 완료",Toast.LENGTH_SHORT).show()
                    finish()
                }catch(e:CancellationException){throw e}catch(e:Exception){
                    status.text="계정 확인 실패: "+e.javaClass.simpleName
                    save.isEnabled=true
                }
            }
        }
    }
    override fun onDestroy(){scope.cancel();if(::web.isInitialized){web.stopLoading();web.destroy()};super.onDestroy()}
}
