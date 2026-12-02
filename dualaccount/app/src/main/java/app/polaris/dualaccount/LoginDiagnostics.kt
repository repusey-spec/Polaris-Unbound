package app.polaris.dualaccount

import android.content.Context
import android.util.AtomicFile
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Per-process, per-slot bounded diagnostics. Callers supply only safe event labels,
 * sanitized host names, error codes and exception class names. No URL paths, query strings or credentials. */
internal object LoginDiagnostics {
    private fun file(ctx:Context,slot:Slot)=AtomicFile(File(ctx.noBackupFilesDir,"login_diag_"+slot.label+".txt"))
    fun read(ctx:Context,slot:Slot):String=runCatching{
        String(file(ctx,slot).readFully(),Charsets.UTF_8)
    }.getOrDefault("")
    @Synchronized fun add(ctx:Context,slot:Slot,event:String){
        runCatching{
            val time=SimpleDateFormat("MM-dd HH:mm:ss",Locale.US).format(Date())
            val lines=(read(ctx,slot).lineSequence().filter{it.isNotBlank()}.toList()+("$time "+event.take(180))).takeLast(500)
            val f=file(ctx,slot)
            val stream=f.startWrite()
            try{stream.write(lines.joinToString("\n").toByteArray(Charsets.UTF_8));f.finishWrite(stream)}
            catch(e:Exception){f.failWrite(stream);throw e}
        }
    }
}
