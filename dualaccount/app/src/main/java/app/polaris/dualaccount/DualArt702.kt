package app.polaris.dualaccount

import android.content.Context
import android.graphics.*
import android.net.Uri
import com.dd3boh.outertune.playback.AutoArt
import java.security.MessageDigest

/** Only registered YouTube image addresses, never arbitrary provider URLs or credentials. */
object DualArt702 {
    data class Cover(val url:String?,val badge:String?,val mark:String?)
    private val entries=LinkedHashMap<String,Cover>(128,0.75f,true)
    private fun allowed(s:String?):String? {
        val u=s?.let{runCatching{Uri.parse(it)}.getOrNull()}?:return null
        val h=u.host?.lowercase()?:return null
        return s.takeIf{u.scheme=="https"&&u.userInfo==null&&
            (h=="i.ytimg.com"||h=="i9.ytimg.com"||h.endsWith(".googleusercontent.com")||h.endsWith(".ggpht.com")||h=="yt3.ggpht.com")}
    }
    @Synchronized fun get(id:String)=entries[id]
    @Synchronized fun uri(ctx:Context,url:String?,badge:String?=null,mark:String?=null):Uri {
        val c=Cover(allowed(url),badge,mark)
        val id=MessageDigest.getInstance("SHA-256").digest(c.toString().toByteArray()).joinToString(""){"%02x".format(it.toInt() and 255)}
        entries[id]=c
        while(entries.size>2000)entries.remove(entries.keys.first())
        return AutoArt.uri(ctx,"dual",id)
    }
    fun songUrl(t:Track)=allowed(t.thumbnail)?:("https://i.ytimg.com/vi/"+t.id+"/hqdefault.jpg")
    fun bitmap(base:Bitmap?,cover:Cover?):Bitmap {
        val out=Bitmap.createBitmap(320,320,Bitmap.Config.ARGB_8888)
        val c=Canvas(out);val p=Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
        c.drawColor(Color.rgb(30,33,35))
        if(base!=null)c.drawBitmap(base,null,Rect(0,0,320,320),p)
        else {
            p.color=Color.WHITE;p.style=Paint.Style.STROKE;p.strokeWidth=9f
            if(cover?.mark=="Moods") {
                for(i in 0..4){val h=listOf(55,100,150,100,55)[i];val x=68f+i*46;c.drawLine(x,160f-h/2,x,160f+h/2,p)}
            } else {
                c.drawRoundRect(76f,88f,244f,232f,15f,15f,p)
                for(i in 0..2)c.drawLine(101f,122f+i*37,214f,122f+i*37,p)
            }
            p.style=Paint.Style.FILL
            cover?.mark?.takeIf{it=="R"||it=="P"}?.let{
                p.color=if(it=="R")Color.rgb(48,133,224) else Color.rgb(159,101,53)
                c.drawCircle(246f,76f,36f,p);p.color=Color.WHITE;p.textSize=44f
                p.typeface=Typeface.DEFAULT_BOLD;p.textAlign=Paint.Align.CENTER;c.drawText(it,246f,91f,p)
            }
        }
        cover?.badge?.forEachIndexed{i,ch->
            val x=48f+i*75
            p.style=Paint.Style.FILL;p.color=if(ch=='R')Color.rgb(30,114,205) else Color.rgb(154,91,40)
            c.drawCircle(x,272f,35f,p);p.color=Color.WHITE;p.style=Paint.Style.STROKE;p.strokeWidth=4f
            c.drawCircle(x,272f,32f,p);p.style=Paint.Style.FILL
            p.textAlign=Paint.Align.CENTER;p.typeface=Typeface.DEFAULT_BOLD;p.textSize=45f;c.drawText(ch.toString(),x,288f,p)
        }
        return out
    }
}
