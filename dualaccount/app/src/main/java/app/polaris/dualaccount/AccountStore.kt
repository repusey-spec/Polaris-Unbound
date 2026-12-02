package app.polaris.dualaccount

import android.app.Application
import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import android.webkit.WebView
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import org.json.JSONObject

enum class Slot(val label: String) { REPUSY("repusy"), PARAN("paran") }
class DualApp : Application() {
    override fun onCreate() {
        super.onCreate()
        when {
            getProcessName().endsWith(":repusylogin") -> WebView.setDataDirectorySuffix("repusy")
            getProcessName().endsWith(":paranlogin") -> WebView.setDataDirectorySuffix("paran")
        }
    }
}
class Account(val cookie: String, val visitor: String?, val dataId: String?,
              val name: String, val email: String?, val handle: String?) {
    fun identity(): String = (email.orEmpty().trim().lowercase() + "|" + handle.orEmpty().trim().lowercase())
    fun hasIdentity(): Boolean = !email.isNullOrBlank() || !handle.isNullOrBlank()
    // Never include session credentials in logs, toString or UI.
    override fun toString() = "Account(redacted)"
}
object AccountStore {
    private fun file(ctx: Context, slot: Slot) = AtomicFile(File(ctx.noBackupFilesDir,"dual_"+slot.label+".enc"))
    private fun key(slot: Slot, create: Boolean): SecretKey? {
        val ks=KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val alias="polaris_dual_v1_"+slot.label
        (ks.getKey(alias,null) as? SecretKey)?.let { return it }
        if (!create) return null
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256).build())
        }.generateKey()
    }
    private fun JSONObject.optText(k:String)=optString(k,"").takeIf { it.isNotBlank() && it!="null" }
    fun read(ctx:Context,slot:Slot):Account? = runCatching {
        val f=file(ctx,slot)
        val bytes=f.readFully()
        require(bytes.size in 29..262144)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,key(slot,false) ?: return null,GCMParameterSpec(128,bytes.copyOfRange(0,12)))
        cipher.updateAAD(slot.label.toByteArray())
        val o=JSONObject(String(cipher.doFinal(bytes.copyOfRange(12,bytes.size)),Charsets.UTF_8))
        Account(o.getString("cookie"),o.optText("visitor"),o.optText("dataId"),o.getString("name"),o.optText("email"),o.optText("handle"))
    }.getOrNull()
    fun save(ctx:Context,slot:Slot,a:Account) {
        val o=JSONObject().put("cookie",a.cookie).put("visitor",a.visitor).put("dataId",a.dataId)
            .put("name",a.name).put("email",a.email).put("handle",a.handle)
        val c=Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE,key(slot,true) ?: error("key"))
        require(c.iv.size==12)
        c.updateAAD(slot.label.toByteArray())
        val bytes=c.iv+c.doFinal(o.toString().toByteArray(Charsets.UTF_8))
        require(bytes.size<=262144)
        val f=file(ctx,slot)
        val out=f.startWrite()
        try { out.write(bytes); f.finishWrite(out) } catch(e:Exception){ f.failWrite(out);throw e }
    }
}
