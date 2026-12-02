package app.polaris.dualaccount

import android.content.Context
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Account identity is revalidated before a user-initiated write. No global auth mutation. */
object DualLikes702 {
    private data class Snapshot(val identity:String,val ids:Set<String>,val at:Long)
    private val snapshots=java.util.concurrent.ConcurrentHashMap<Slot,Snapshot>()
    private val locks=Slot.entries.associateWith{Mutex()}
    private fun identity(a:Account)=a.identity()+"|"+a.dataId.orEmpty()
    fun state(slot:Slot,id:String):Boolean?=snapshots[slot]?.let{id in it.ids}
    private suspend fun snapshot(ctx:Context,s:Slot,a:Account,force:Boolean=false):Snapshot?{
        val k=identity(a)
        snapshots[s]?.takeIf{it.identity==k&&!force&&System.currentTimeMillis()-it.at in 0..120000}?.let{return it}
        snapshots.remove(s)
        val page=Library(a).use{it.validate();it.songs("LM")}
        if(!page.complete||AccountStore.read(ctx,s)?.let(::identity)!=k)return null
        return Snapshot(k,page.items.map{it.id}.toSet(),System.currentTimeMillis()).also{snapshots[s]=it}
    }
    suspend fun refresh(ctx:Context)=coroutineScope{
        Slot.entries.map{s->async(Dispatchers.IO){
            locks.getValue(s).withLock{
                try{withTimeout(25000){val a=AccountStore.read(ctx,s);if(a==null)snapshots.remove(s) else snapshot(ctx,s,a);Unit}}
                catch(e:TimeoutCancellationException){Unit}catch(e:CancellationException){throw e}catch(e:Exception){Unit}
            }
        }}.awaitAll()
    }
    suspend fun toggle(ctx:Context,s:Slot,id:String):Boolean=withContext(Dispatchers.IO){
        if(!id.matches(Regex("[A-Za-z0-9_-]{11}")))return@withContext false
        locks.getValue(s).withLock{
            try{withTimeout(30000){
                val a=AccountStore.read(ctx,s)?:return@withTimeout false
                val old=snapshot(ctx,s,a)?:return@withTimeout false
                val desired=id !in old.ids
                val ok=Library(a).use{lib->
                    lib.validate()
                    if(AccountStore.read(ctx,s)?.let(::identity)!=identity(a))false else lib.writeLike(id,desired)
                }
                if(!ok)return@withTimeout false
                if(AccountStore.read(ctx,s)?.let(::identity)!=identity(a)){snapshots.remove(s);return@withTimeout false}
                snapshots[s]=old.copy(ids=if(desired)old.ids+id else old.ids-id,at=System.currentTimeMillis())
                DualCarCatalog.invalidateLikes(ctx,s)
                true
            }}catch(e:TimeoutCancellationException){false}catch(e:CancellationException){throw e}catch(e:Exception){false}
        }
    }
}
