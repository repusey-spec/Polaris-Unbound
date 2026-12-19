"""First 8.0 retirement: remove sleep timer UI and active runtime, keep legacy keys inert."""
import re, sys
from pathlib import Path
root=Path(sys.argv[1])
base=root/'app/src/main/java/com/dd3boh/outertune'
tests=root/'app/src/test/java/com/dd3boh/outertune'
def between(s,a,b,repl=''):
    assert s.count(a)==1, a
    i=s.index(a); j=s.index(b,i+len(a))
    return s[:i]+repl+s[j:]
def sub(s,pat,repl='',count=1):
    s,n=re.subn(pat,repl,s,flags=re.M)
    assert n==count,(pat,n,count)
    return s
def edit(p,f):
    s=p.read_text(); t=f(s); assert t!=s,p; p.write_text(t)
def drop_imports(s):
    return re.sub(r'^import .*\b(?:SleepTimer\w*|SleepSchedule\w*|ScheduledSleep|rememberSleepTimerState)\s*\n','',s,flags=re.M)
def service(s):
    s=drop_imports(s)
    s=between(s,'    lateinit var sleepTimer: SleepTimer','    /** Fade between tracks.')
    s=sub(s,r'^    private val sleepTimerNotification by lazy \{ SleepTimerNotification\(this\) \}\n\n')
    s=between(s,"                // The sleep timer pauses whatever plays,","                transitionFade = TransitionFade")
    s=sub(s,r'^            sleepTimer = SleepTimer\(scope, routed\)\n            routed.addListener\(sleepTimer\)\n')
    s=sub(s,r'combine\(sleepTimer.fadeFactor,proximityVolume.factor,transitionFade.factor\)\{a,b,c->a\*b\*c\}', 'combine(proximityVolume.factor,transitionFade.factor){a,b->a*b}')
    s=between(s,'            // A sleep timer counts down and fades','            // On the service scope, which is the player\'s thread')
    s=sub(s,r' \|\| sleepTimer.isActive')
    s=between(s,'    /**\n     * One look of the sleep timer','    override fun onIsPlayingChanged')
    s=sub(s,r'^ +playingNow.value = isPlaying\n',count=2)
    s=sub(s,r'^        songChanges.value \+= 1\n')
    s=between(s,'        // The timer ran on the scope','        // ConnectivityManager holds')
    s=between(s,'        /** How often the sleep timer countdown','        const val CHANNEL_ID')
    s=sub(s,r'^import androidx.compose.runtime.snapshotFlow\n')
    s=sub(s,r'^import java.time.LocalDate\n')
    s=sub(s,r'^import java.time.ZonedDateTime\n')
    return s
edit(base/'playback/MusicService.kt',service)
def player(s):
    s=drop_imports(s)
    s=between(s,'            // Sleep timer, lyrics and the menu','            // Glass for the connected buttons')
    s=between(s,'            val timerCircle:', '            val likeCircle:')
    s=sub(s,r'PlayerPin.TIMER -> timerCircle\(\)', 'PlayerPin.TIMER -> Unit')
    # Compact landscape controls had a separate unconditional timer button.
    s=sub(s,r'^ +timerCircle\(\)\n')
    assert 'timerCircle' not in s
    # Both retired branches remain exhaustive Kotlin cases, returning no UI.
    s=sub(s,r'^(\s*)PlayerPin.TIMER -> PlayerActionSegment\(\n[\s\S]*?^\1\)\n',r'\1PlayerPin.TIMER -> Unit\n',count=2)
    return s
edit(base/'ui/player/Player.kt',player)
def menu(s):
    s=drop_imports(s)
    s=between(s,'    val (sleepTimerEnabled, sleepTimerTimeLeft)','    var showDetailsDialog')
    return between(s,'        SleepTimerGridMenu(','        GridMenuItem(')
edit(base/'ui/menu/PlayerMenu.kt',menu)
edit(base/'ui/menu/GridMenu.kt',lambda s:s[:s.index('\nfun LazyGridScope.SleepTimerGridMenu(')]+'\n')
def frag(s):
    s=drop_imports(s)
    s=between(s,'    val (sleepTimerFade, onSleepTimerFadeChange)','    SwitchPreference(')
    return between(s,'    SwitchPreference(\n        modifier = Modifier.settingRow(R.string.sleep_timer_fade)', '/**\n * What this device can do for spatial audio','}\n\n')
edit(base/'ui/screens/settings/fragments/PlayerFrag.kt',frag)
edit(base/'ui/screens/settings/SettingsIndex.kt',lambda s:sub(s,r'^    SettingEntry\(Tour.ROUTE_PLAYER, R.string.sleep_(?:timer|schedule)[^\n]*\n',count=5))
def pins(s):
    s=s.replace('CLASSIC(listOf(PlayerPin.SHARE, PlayerPin.TIMER, PlayerPin.LIKE), 3, listOf(PlayerPin.TIMER, PlayerPin.LIKE))','CLASSIC(listOf(PlayerPin.SHARE, PlayerPin.LIKE), 3, listOf(PlayerPin.LIKE))')
    s=s.replace('CONNECTED_TITLE(listOf(PlayerPin.TIMER, PlayerPin.SHARE, PlayerPin.LIKE), 2, listOf(PlayerPin.SHARE, PlayerPin.LIKE))','CONNECTED_TITLE(listOf(PlayerPin.SHARE, PlayerPin.LIKE), 2, listOf(PlayerPin.SHARE, PlayerPin.LIKE))')
    s=s.replace('CONNECTED_ROW(listOf(PlayerPin.SHARE, PlayerPin.LIKE, PlayerPin.TIMER), 3, listOf(PlayerPin.TIMER))','CONNECTED_ROW(listOf(PlayerPin.SHARE, PlayerPin.LIKE), 3, emptyList())')
    return s.replace('        val now = pins[place].orEmpty()','        if (pin !in place.order) return pins\n        val now = pins[place].orEmpty()')
edit(base/'ui/player/PlayerPins.kt',pins)
edit(base/'ui/screens/settings/fragments/PlayerButtonsFrag.kt',lambda s:s.replace('PlayerPin.entries.forEach { pin ->','place.order.forEach { pin ->'))
edit(base/'ui/screens/walkthrough/Walkthrough.kt',lambda s:between(s,'    NewThing(\n        id = "sleep_schedule",','    NewThing(\n        id = "content_filters",'))
# Legacy preference keys and old enum values are intentionally kept to parse backups; no active timer uses them.
files=['constants/SleepTimerDefaults.kt','playback/SleepTimer.kt','playback/ScheduledSleep.kt','playback/SleepTimerNotification.kt','ui/component/SleepTimer.kt']
for x in files:
    (base/x).unlink()
# Only tests of the retired implementation are deleted. Retain generic pause, offload, and playback tests.
for x in ['playback/SleepTimerSongEndTest.kt','playback/ScheduledSleepTest.kt','ui/component/SleepTimerTest.kt']:
    (tests/x).unlink()
edit(tests/'playback/PolarisRetirement720Test.kt',lambda s:s.replace('assertFalse(PlayerPins.read("").values.flatten().contains(PlayerPin.LYRICS))','assertFalse(PlayerPins.read("").values.flatten().contains(PlayerPin.LYRICS))\n        assertFalse(PlayerPins.read("").values.flatten().contains(PlayerPin.TIMER))\n        assertFalse(PlayerPins.read("CLASSIC=TIMER+LIKE;CONNECTED_ROW=TIMER").values.flatten().contains(PlayerPin.TIMER))'))
# Static guarantees before build.
for p in [base/'playback/MusicService.kt',base/'ui/player/Player.kt',base/'ui/menu/PlayerMenu.kt',base/'ui/screens/settings/fragments/PlayerFrag.kt']:
    assert not re.search(r'\bsleepTimer\b|SleepTimerDialog|ScheduledSleep|rememberSleepTimerState',p.read_text()),p
print('Sleep timer retirement applied: no runtime or visible timer entry; saved old selections cannot re-enable it.')
# Adjust tests that asserted retired behavior, leave other assertions alone.
edit(tests/'ui/screens/walkthrough/WelcomeBackTest.kt',lambda s:s.replace('"sleep_schedule", ',''))
edit(tests/'ui/screens/settings/SettingsSearchApproximateTest.kt',lambda s:sub(s,r'^        "(?:sleep timr|timer)" to listOf\("Sleep timer on a schedule", "Timer length"\),\n',count=2))
edit(tests/'playback/BatteryUseWiringTest.kt',lambda s:s.replace(', "sleepTimer.isActive",',',').replace('        assertTrue("snapshotFlow { sleepTimer.isActive }.distinctUntilChanged()" in service)','        assertFalse("snapshotFlow { sleepTimer.isActive }" in service)'))
# Prior suite assumed pre-7.20 pin ordering; align the active choices with the retirement.
def pin_tests(s):
    start=s.index('    @Test\n    fun `never chosen')
    end=s.index('    @Test\n    fun `the player draws',start)
    return s[:start]+'''    @Test
    fun `defaults and migrated pins never contain retired actions`() {
        val defaults = PlayerPins.read("")
        assertEquals(listOf(LIKE), defaults[PinPlace.CLASSIC])
        assertEquals(listOf(SHARE, LIKE), defaults[PinPlace.CONNECTED_TITLE])
        assertEquals(emptyList<PlayerPin>(), defaults[PinPlace.CONNECTED_ROW])
        val migrated = PlayerPins.read("CLASSIC=SHARE+TIMER+LYRICS+LIKE;CONNECTED_ROW=TIMER+LYRICS")
        assertEquals(listOf(SHARE, LIKE), migrated[PinPlace.CLASSIC])
        assertEquals(emptyList<PlayerPin>(), migrated[PinPlace.CONNECTED_ROW])
        for (place in PinPlace.entries) {
            assertEquals(defaults, PlayerPins.toggle(defaults, place, TIMER))
            assertEquals(defaults, PlayerPins.toggle(defaults, place, LYRICS))
        }
    }

    @Test
    fun `active pins still toggle move and preserve chosen empty state`() {
        val defaults = PlayerPins.read("")
        val extra = PlayerPins.toggle(defaults, PinPlace.CLASSIC, SHARE)
        assertEquals(listOf(SHARE, LIKE), extra[PinPlace.CLASSIC])
        val moved = PlayerPins.toggle(extra, PinPlace.CONNECTED_ROW, LIKE)
        assertEquals(listOf(LIKE), moved[PinPlace.CONNECTED_ROW])
        assertEquals(listOf(SHARE), moved[PinPlace.CONNECTED_TITLE])
        val empty = PlayerPins.toggle(defaults, PinPlace.CLASSIC, LIKE)
        assertEquals(emptyList<PlayerPin>(), PlayerPins.read(PlayerPins.write(empty))[PinPlace.CLASSIC])
        assertEquals(defaults, PlayerPins.reset(moved, PinPlace.entries))
    }

'''+s[end:]
edit(tests/'ui/player/PlayerPinsTest.kt',pin_tests)
print('Updated retirement-specific tests; compilation and unit-test execution still required.')
