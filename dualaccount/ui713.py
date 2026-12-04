#!/usr/bin/env python3
"""7.13 pending UI-only change: photo-approved 3-segment BASS ring and shared radio icon.
Preserve EQ, session commands, streaming engine, VPN and settings behavior.
"""
from pathlib import Path
from math import sin, cos, radians
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
draw=root/"app/src/main/res/drawable"
def one(s,a,b):
    assert s.count(a)==1,(a[:180],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):p.write_text(one(p.read_text(),a,b))

# The photo mockup is the source of truth, not the inconsistent concept sheet:
# a continuous hollow white OFF ring, exactly three equal 120-degree sectors
# in active states, progressing clockwise from 12 o'clock. White/alpha only
# to match the AA host's monochrome media controls. Transparent interior.
def point(deg):
    r=10.3
    return f"{12+r*cos(radians(deg)):.4f},{12+r*sin(radians(deg)):.4f}"
def arc(start,end):
    return f"M{point(start)} A10.3,10.3 0,0,1 {point(end)}"
def stroke(path,width,alpha=1):
    return (f'<path android:fillColor="#00000000" android:strokeColor="#FFFFFFFF" '
            f'android:strokeAlpha="{alpha}" android:strokeWidth="{width}" '
            f'android:strokeLineCap="round" android:strokeLineJoin="round" '
            f'android:pathData="{path}"/>')
# Outlined lettering is part of the vector, not a text overlay which AA can hide.
letters=(
    "M5.05,14.2 V9.8 H6.55 Q7.8,9.8 7.8,10.9 Q7.8,12 6.55,12 H5.05 "
    "M6.55,12 Q8.0,12 8.0,13.1 Q8.0,14.2 6.55,14.2 H5.05 "
    "M9.1,14.2 L10.6,9.8 L12.1,14.2 M9.65,12.7 H11.55 "
    "M16.0,10.2 Q15.4,9.7 14.55,9.8 Q13.25,9.8 13.25,10.9 "
    "Q13.25,11.65 14.65,12.05 Q16.0,12.4 16.0,13.2 "
    "Q16.0,14.3 14.65,14.3 Q13.8,14.3 13.15,13.85 "
    "M20.0,10.2 Q19.4,9.7 18.55,9.8 Q17.25,9.8 17.25,10.9 "
    "Q17.25,11.65 18.65,12.05 Q20.0,12.4 20.0,13.2 "
    "Q20.0,14.3 18.65,14.3 Q17.8,14.3 17.15,13.85"
)
# Center the lettering (horizontal bounds 5.05..20 -> midpoint 12.525).
for level in range(4):
    ring=stroke("M12,1.7 A10.3,10.3 0,1,1 12,22.3 A10.3,10.3 0,1,1 12,1.7 Z",1.45) if level==0 else "".join(
        stroke(arc(-90+120*j+5,-90+120*(j+1)-5),1.9,1 if j<level else 0.32)
        for j in range(3))
    (draw/f"polaris713_bass_{level}.xml").write_text(
        '<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24">'+ring+
        '<group android:translateX="-0.525">'+stroke(letters,0.85)+'</group></vector>',encoding="utf-8")

# Match the actual index resource installed by aa614.py, not a Media3 stock icon.
assert 'drawableUri(R.drawable.polaris614_nav_radio)' in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
p=host/"playback/MusicService.kt"
s=p.read_text()
# Scope the replacement to Polaris's FM-switch command. The upstream player
# has a separate ICON_RADIO button, which must not be touched.
import re
fm_pattern=r'CommandButton\.Builder\(CommandButton\.ICON_RADIO\)(\s*)\.setDisplayName\("FM Radio"\)(\s*\.setSessionCommand\(androidx\.media3\.session\.SessionCommand\(AaRoutes705\.FM,android\.os\.Bundle\.EMPTY\)\))'
s,n=re.subn(fm_pattern,lambda m:'CommandButton.Builder()'+m.group(1)+'.setCustomIconResId(R.drawable.polaris713_radio_label)'+m.group(1)+'.setDisplayName("라디오")'+m.group(2),s)
assert n==1,("Polaris FM switch action",n)
for i in range(4):
    s=one(s,f"R.drawable.polaris712_bass_{i}",f"R.drawable.polaris713_bass_{i}")
# Restore the photo's control order: streaming note first, BASS last.
a=s.index('            val fmLayout707=(if(carActive704)listOf(')
b=s.index('            mediaSession.setCustomLayout(fmLayout707)',a)
s=s[:a]+'''            val fmLayout707=(if(carActive704 && stream707!=null)listOf(
                CommandButton.Builder().setCustomIconResId(R.drawable.music_note)
                    .setDisplayName("Streaming")
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.STREAM,android.os.Bundle.EMPTY))
                    .build()
            )else emptyList()) + if(carActive704)listOf(
                CommandButton.Builder()
                    .setCustomIconResId(bassIcon712)
                    .setDisplayName("BASS · 저음줄임: "+currentBass712.label)
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))
                    .build()
            )else emptyList()
'''+s[b:]
# Embed the Korean labels in the drawable, so they survive hosts which hide
# CommandButton displayName. Preserve the actual index radio and note shapes
# by wrapping their original vector paths in scaled groups, not redrawing them.
import copy
import xml.etree.ElementTree as ET
ns="{http://schemas.android.com/apk/res/android}"
ET.register_namespace("android",ns[1:-1])
# Small, geometric Hangul glyphs. All are six-unit line glyphs, monochrome.
glyph={
    "스":"M0.7,3 L3,0.7 L5.3,3 M0.5,5.4 H5.5",
    "트":"M0.9,0.6 H5.1 M0.9,0.6 V3.4 H5.1 M0.9,2 H4.6 M0.5,5.5 H5.5",
    "리":"M0.5,0.7 H3 V2.8 H0.5 V5.3 H3.3 M5.2,0.5 V5.5",
    "밍":"M0.6,0.6 H3.3 V3 H0.6 Z M5.2,0.5 V3.2 M1.5,4.7 A1.5,1.1 0,1,1 4.5,4.7 A1.5,1.1 0,1,1 1.5,4.7",
    "라":"M0.5,0.7 H2.9 V2.7 H0.5 V5.3 H3.1 M4.5,0.5 V5.5 M4.5,2.8 H5.8",
    "디":"M3.3,0.7 H0.6 V5.2 H3.3 M5.2,0.5 V5.5",
    "오":"M1.2,2 A1.8,1.5 0,1,1 4.8,2 A1.8,1.5 0,1,1 1.2,2 M3,3.8 V5.5 M0.5,5.5 H5.5",
}
def labelled(source,target,label,scale,tx,ty):
    src=ET.parse(draw/(source+".xml")).getroot()
    v=ET.Element("vector",{ns+"width":"24dp",ns+"height":"24dp",ns+"viewportWidth":"24",ns+"viewportHeight":"24"})
    group=ET.SubElement(v,"group",{ns+"scaleX":str(scale),ns+"scaleY":str(scale),ns+"translateX":str(tx),ns+"translateY":str(ty)})
    for child in src:
        group.append(copy.deepcopy(child))
    # 4 letters across ~22dp; 3 letters use a slightly larger label.
    size=0.91 if len(label)==4 else 1.0
    x=(24-6*size*len(label))/2
    for i,c in enumerate(label):
        g=ET.SubElement(v,"group",{ns+"translateX":str(round(x+i*6*size,3)),ns+"translateY":"17.05",ns+"scaleX":str(size),ns+"scaleY":str(size)})
        ET.SubElement(g,"path",{ns+"fillColor":"#00000000",ns+"strokeColor":"#FFFFFFFF",ns+"strokeWidth":"0.76",ns+"strokeLineCap":"round",ns+"strokeLineJoin":"round",ns+"pathData":glyph[c]})
    ET.ElementTree(v).write(draw/(target+".xml"),encoding="utf-8",xml_declaration=True)
labelled("polaris614_nav_radio","polaris713_radio_label","라디오",0.75,3.0,-1.0)
labelled("music_note","polaris713_stream_label","스트리밍",0.0194,2.688,-1.328)
s=one(s,'''CommandButton.Builder().setCustomIconResId(R.drawable.music_note)
                    .setDisplayName("Streaming")''','''CommandButton.Builder().setCustomIconResId(R.drawable.polaris713_stream_label)
                    .setDisplayName("스트리밍")''')
assert s.count("setCustomIconResId(R.drawable.polaris713_radio_label)")==1
assert s.count("setCustomIconResId(R.drawable.polaris713_stream_label)")==1
p.write_text(s)
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100712","versionCode = 100713")
edit(g,'versionName = "7.12"','versionName = "7.13"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.12","Polaris 7.13")
    if s!=t:p.write_text(t)
# Structural checks: exact three outer arcs for active icons; continuous OFF.
import xml.etree.ElementTree as ET
ns="{http://schemas.android.com/apk/res/android}"
for i in range(4):
    tree=ET.parse(draw/f"polaris713_bass_{i}.xml").getroot()
    rings=tree.findall("path")
    assert len(rings)==(1 if i==0 else 3)
    assert sum(float(r.get(ns+"strokeAlpha"))==1 for r in rings)==(1 if i==0 else i)
    assert len(tree.findall("group/path"))==1
print("PASS 7.13 UI: photo-matched OFF/1/2/3 ring, BASS lettering, shared index radio icon, streaming-note then BASS; no engine or VPN changes")
