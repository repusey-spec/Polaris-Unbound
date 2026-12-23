from pathlib import Path
import sys, zipfile, xml.etree.ElementTree as E
r=Path(sys.argv[1]); app=r/'app'; res=app/'src/main/res'; h=app/'src/main/java/com/dd3boh/outertune'
s=(h/'polaris/PolarisVpnActivity.kt').read_text()
assert 'PolarisCaptcha807(this)' in s and 'challenge.setRows(rows)' in s and 'setImageBitmap(bitmap)' not in s
s=(h/'polaris/PolarisCaptcha807.kt').read_text()
assert 'CaptchaFit807.cell' in s and 'canvas.drawRect' in s and 'dp(112)' in s
s=(h/'MainActivity.kt').read_text()
assert 'startDestination = startTab' in s and 'lastTabPrefs.edit().putString("route", route).apply()' in s and 'Screens.polarisTabs.any { it.route == route }' in s
assert 'versionCode = 100807' in (app/'build.gradle.kts').read_text()
names={'connected','connecting','disconnected','connection_error','ic_stat_vpn','ic_stat_vpn_empty_halo','ic_stat_vpn_offline','ic_stat_vpn_outline'}
count=0
with zipfile.ZipFile(app/'libs/windscribe-core.aar') as z:
 for n in z.namelist():
  p=Path(n)
  if n.startswith('res/') and p.suffix=='.png' and p.stem in names:
   q=res/p.parent.name/(p.stem+'.xml')
   assert E.parse(q).getroot().tag=='vector',q
   count+=1
assert count==32,count
print('8.07 source validation passed: 32 VPN status overrides, bounded CAPTCHA and last tab')
