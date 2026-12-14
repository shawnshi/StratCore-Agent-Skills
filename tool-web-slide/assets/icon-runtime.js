/*
 * Dependency-free vector icon runtime for offline Standalone HTML decks (96 Curated Icons).
 * Implements Lucide-compatible createIcons() API and exposes window.lucide.iconNames for QA auditing.
 */
(function installLocalIconRuntime(global) {
  if (global.lucide?.createIcons) return;

  const N = {
    activity: [['path',{d:'M22 12h-4l-3 9L9 3l-3 9H2'}]],
    'alert-octagon': [['polygon',{points:'7.86 2 16.14 2 22 7.86 22 16.14 16.14 22 7.86 22 2 16.14 2 7.86 7.86 2'}],['line',{x1:'12',y1:'8',x2:'12',y2:'12'}],['line',{x1:'12',y1:'16',x2:'12.01',y2:'16'}]],
    archive: [['rect',{x:'2',y:'3',width:'20',height:'5',rx:'1'}],['path',{d:'M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8'}],['path',{d:'M10 12h4'}]],
    'arrow-down': [['path',{d:'M12 5v14'}],['path',{d:'m19 12-7 7-7-7'}]],
    'arrow-left': [['path',{d:'m12 19-7-7 7-7'}],['path',{d:'M19 12H5'}]],
    'arrow-right': [['path',{d:'M5 12h14'}],['path',{d:'m12 5 7 7-7 7'}]],
    'arrow-up': [['path',{d:'m5 12 7-7 7 7'}],['path',{d:'M12 19V5'}]],
    'arrow-up-right': [['path',{d:'M7 7h10v10'}],['path',{d:'M7 17 17 7'}]],
    award: [['circle',{cx:'12',cy:'8',r:'6'}],['path',{d:'M15.477 12.89 17 22l-5-3-5 3 1.523-9.11'}]],
    'bar-chart-2': [['line',{x1:'18',y1:'20',x2:'18',y2:'10'}],['line',{x1:'12',y1:'20',x2:'12',y2:'4'}],['line',{x1:'6',y1:'20',x2:'6',y2:'14'}]],
    'bar-chart-3': [['path',{d:'M3 3v18h18'}],['path',{d:'M18 17V9'}],['path',{d:'M13 17V5'}],['path',{d:'M8 17v-3'}]],
    blocks: [['rect',{width:'7',height:'7',x:'14',y:'3',rx:'1'}],['path',{d:'M10 21V8a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v12a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-5a1 1 0 0 0-1-1H3'}]],
    'book-open': [['path',{d:'M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z'}],['path',{d:'M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z'}]],
    bot: [['path',{d:'M12 8V4H8'}],['rect',{width:'16',height:'12',x:'4',y:'8',rx:'2'}],['path',{d:'M2 14h2M20 14h2M15 13v2M9 13v2'}]],
    box: [['path',{d:'M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z'}],['path',{d:'m3.3 7 8.7 5 8.7-5M12 22V12'}]],
    boxes: [['path',{d:'M2.97 12.92A2 2 0 0 0 2 14.63v3.24a2 2 0 0 0 .97 1.71l3 1.8a2 2 0 0 0 2.06 0L12 19v-5.5l-5-3-4.03 2.42Z'}],['path',{d:'m7 16.5-4.74-2.85M7 16.5l5-3M7 16.5v5.17'}],['path',{d:'M12 13.5V19l3.97 2.38a2 2 0 0 0 2.06 0l3-1.8a2 2 0 0 0 .97-1.71v-3.24a2 2 0 0 0-.97-1.71L17 10.5l-5 3Z'}],['path',{d:'m17 16.5-5-3M17 16.5l4.74-2.85M17 16.5v5.17'}],['path',{d:'M7.97 4.42A2 2 0 0 0 7 6.13v4.37l5 3 5-3V6.13a2 2 0 0 0-.97-1.71l-3-1.8a2 2 0 0 0-2.06 0l-3 1.8Z'}],['path',{d:'M12 8 7.26 5.15M12 8l4.74-2.85M12 13.5V8'}]],
    brain: [['path',{d:'M9.5 4A2.5 2.5 0 0 0 7 6.5v.4A3 3 0 0 0 5 12v.5A3.5 3.5 0 0 0 8.5 16H9v1.5a2.5 2.5 0 0 0 5 0V16h.5a3.5 3.5 0 0 0 3.5-3.5V12a3 3 0 0 0-2-5.1v-.4A2.5 2.5 0 0 0 13.5 4 2.5 2.5 0 0 0 12 4.5 2.5 2.5 0 0 0 9.5 4Z'}],['path',{d:'M12 4.5V19'}],['path',{d:'M8 9h2'}],['path',{d:'M14 13h2'}]],
    briefcase: [['rect',{width:'20',height:'14',x:'2',y:'7',rx:'2',ry:'2'}],['path',{d:'M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16'}]],
    'building-2': [['path',{d:'M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z'}],['path',{d:'M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2'}],['path',{d:'M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2'}],['path',{d:'M10 6h4M10 10h4M10 14h4M10 18h4'}]],
    calculator: [['rect',{width:'16',height:'20',x:'4',y:'2',rx:'2'}],['line',{x1:'8',x2:'16',y1:'6',y2:'6'}],['line',{x1:'16',x2:'16',y1:'14',y2:'18'}],['path',{d:'M8 10h.01M12 10h.01M16 10h.01M8 14h.01M12 14h.01M8 18h.01M12 18h.01'}]],
    calendar: [['rect',{x:'3',y:'4',width:'18',height:'17',rx:'2'}],['path',{d:'M16 2v4M8 2v4M3 10h18'}]],
    check: [['path',{d:'m20 6-11 11-5-5'}]],
    'check-circle': [['circle',{cx:'12',cy:'12',r:'10'}],['path',{d:'m8 12 3 3 5-6'}]],
    'chevron-down': [['path',{d:'m6 9 6 6 6-6'}]],
    'chevron-left': [['path',{d:'m15 18-6-6 6-6'}]],
    'chevron-right': [['path',{d:'m9 18 6-6-6-6'}]],
    'chevron-up': [['path',{d:'m18 15-6-6-6 6'}]],
    circle: [['circle',{cx:'12',cy:'12',r:'10'}]],
    'circle-alert': [['circle',{cx:'12',cy:'12',r:'10'}],['path',{d:'M12 8v4'}],['path',{d:'M12 16h.01'}]],
    'clipboard-check': [['rect',{width:'8',height:'4',x:'8',y:'2',rx:'1',ry:'1'}],['path',{d:'M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2'}],['path',{d:'m9 14 2 2 4-4'}]],
    clock: [['circle',{cx:'12',cy:'12',r:'10'}],['path',{d:'M12 6v6l4 2'}]],
    cloud: [['path',{d:'M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z'}]],
    'code-2': [['path',{d:'m18 16 4-4-4-4'}],['path',{d:'m6 8-4 4 4 4'}],['path',{d:'m14.5 4-5 16'}]],
    coins: [['circle',{cx:'8',cy:'8',r:'6'}],['path',{d:'M18.09 10.37A6 6 0 1 1 10.34 18'}],['path',{d:'M7 6h1v4'}]],
    compass: [['circle',{cx:'12',cy:'12',r:'10'}],['polygon',{points:'16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76'}]],
    cpu: [['rect',{width:'16',height:'16',x:'4',y:'4',rx:'2'}],['rect',{width:'6',height:'6',x:'9',y:'9',rx:'1'}],['path',{d:'M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2'}]],
    crosshair: [['circle',{cx:'12',cy:'12',r:'10'}],['line',{x1:'22',x2:'18',y1:'12',y2:'12'}],['line',{x1:'6',x2:'2',y1:'12',y2:'12'}],['line',{x1:'12',x2:'12',y1:'6',y2:'2'}],['line',{x1:'12',x2:'12',y1:'22',y2:'18'}]],
    database: [['ellipse',{cx:'12',cy:'5',rx:'8',ry:'3'}],['path',{d:'M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5'}],['path',{d:'M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7'}]],
    dna: [['path',{d:'M2 15c6.667-6 13.333 0 20-6'}],['path',{d:'M9 22c1.798-1.998 2.518-3.995 2.807-5.993'}],['path',{d:'M15 2c-1.798 1.998-2.518 3.995-2.807 5.993'}]],
    download: [['path',{d:'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4'}],['polyline',{points:'7 10 12 15 17 10'}],['line',{x1:'12',x2:'12',y1:'15',y2:'3'}]],
    eye: [['path',{d:'M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z'}],['circle',{cx:'12',cy:'12',r:'3'}]],
    'file-check': [['path',{d:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z'}],['path',{d:'M14 2v6h6'}],['path',{d:'m9 15 2 2 4-4'}]],
    'file-code': [['path',{d:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z'}],['path',{d:'M14 2v6h6'}],['path',{d:'m10 13-2 2 2 2M14 17l2-2-2-2'}]],
    'file-text': [['path',{d:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z'}],['path',{d:'M14 2v6h6M8 13h8M8 17h8'}]],
    filter: [['polygon',{points:'22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3'}]],
    flame: [['path',{d:'M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.38-.5-2-1-3-1.072-2.143-.224-4.054 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.153.433-2.294 1-3a2.5 2.5 0 0 0 2.5 2.5z'}]],
    'flask-conical': [['path',{d:'M10 2v7.527a2 2 0 0 1-.211.896L4.72 20.55a1 1 0 0 0 .9 1.45h12.76a1 1 0 0 0 .9-1.45l-5.069-10.127A2 2 0 0 1 14 9.527V2'}],['path',{d:'M8.5 2h7M7 16h10'}]],
    fullscreen: [['path',{d:'M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3'}]],
    gauge: [['path',{d:'m12 14 4-4'}],['path',{d:'M3.34 19a10 10 0 1 1 17.32 0'}]],
    'git-branch': [['line',{x1:'6',x2:'6',y1:'3',y2:'15'}],['circle',{cx:'18',cy:'6',r:'3'}],['circle',{cx:'6',cy:'18',r:'3'}],['path',{d:'M18 9a9 9 0 0 1-9 9'}]],
    'git-merge': [['circle',{cx:'18',cy:'18',r:'3'}],['circle',{cx:'6',cy:'6',r:'3'}],['path',{d:'M6 21V9a9 9 0 0 0 9 9'}]],
    globe: [['circle',{cx:'12',cy:'12',r:'10'}],['path',{d:'M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20'}],['path',{d:'M2 12h20'}]],
    'graduation-cap': [['path',{d:'M21.42 10.922a1 1 0 0 0-.019-1.838L12.83 5.18a2 2 0 0 0-1.66 0L2.6 9.08a1 1 0 0 0 0 1.832l8.57 3.908a2 2 0 0 0 1.66 0z'}],['path',{d:'M22 10v6'}],['path',{d:'M6 12.5V16a6 3 0 0 0 12 0v-3.5'}]],
    grid: [['rect',{width:'18',height:'18',x:'3',y:'3',rx:'2'}],['path',{d:'M3 9h18M3 15h18M9 3v18M15 3v18'}]],
    'hard-drive': [['line',{x1:'22',x2:'2',y1:'12',y2:'12'}],['path',{d:'M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z'}],['line',{x1:'6',x2:'6.01',y1:'16',y2:'16'}],['line',{x1:'10',x2:'10.01',y1:'16',y2:'16'}]],
    heart: [['path',{d:'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21l7.8-7.5 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z'}]],
    'heart-pulse': [['path',{d:'M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 12 5.3 5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7Z'}],['path',{d:'M3.2 12H7l1.5-3 3 6 1.5-3h7.8'}]],
    history: [['path',{d:'M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8'}],['path',{d:'M3 3v5h5'}],['path',{d:'M12 7v5l4 2'}]],
    hospital: [['path',{d:'M12 7v4M10 9h4'}],['path',{d:'M3 21h18M5 21V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v17M9 21v-4h6v4'}]],
    info: [['circle',{cx:'12',cy:'12',r:'10'}],['path',{d:'M12 16v-4M12 8h.01'}]],
    key: [['circle',{cx:'7.5',cy:'15.5',r:'5.5'}],['path',{d:'m21 2-9.6 9.6'}],['path',{d:'m15.5 7.5 3 3L22 7l-3-3'}]],
    landmark: [['line',{x1:'3',x2:'21',y1:'22',y2:'22'}],['line',{x1:'6',x2:'6',y1:'18',y2:'11'}],['line',{x1:'10',x2:'10',y1:'18',y2:'11'}],['line',{x1:'14',x2:'14',y1:'18',y2:'11'}],['line',{x1:'18',x2:'18',y1:'18',y2:'11'}],['polygon',{points:'12 2 20 7 4 7'}]],
    layers: [['path',{d:'m12 2 9 5-9 5-9-5 9-5Z'}],['path',{d:'m3 12 9 5 9-5M3 17l9 5 9-5'}]],
    'layout-dashboard': [['rect',{width:'7',height:'9',x:'3',y:'3',rx:'1'}],['rect',{width:'7',height:'5',x:'14',y:'3',rx:'1'}],['rect',{width:'7',height:'9',x:'14',y:'12',rx:'1'}],['rect',{width:'7',height:'5',x:'3',y:'16',rx:'1'}]],
    lightbulb: [['path',{d:'M9 18h6M10 22h4'}],['path',{d:'M8.5 14.5A6 6 0 1 1 15.5 14.5c-.9.7-1.5 1.6-1.5 2.5h-4c0-.9-.6-1.8-1.5-2.5Z'}]],
    'line-chart': [['path',{d:'M3 3v18h18'}],['path',{d:'m19 9-5 5-4-4-3 3'}]],
    link: [['path',{d:'M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71'}],['path',{d:'M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71'}]],
    'list-checks': [['path',{d:'m3 17 2 2 4-4'}],['path',{d:'m3 7 2 2 4-4'}],['path',{d:'M13 6h8M13 12h8M13 18h8'}]],
    lock: [['rect',{x:'3',y:'11',width:'18',height:'11',rx:'2'}],['path',{d:'M7 11V7a5 5 0 0 1 10 0v4'}]],
    menu: [['path',{d:'M4 6h16M4 12h16M4 18h16'}]],
    'message-square': [['path',{d:'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'}]],
    microscope: [['path',{d:'M6 18h8M3 22h18M14 22a7 7 0 1 0 0-14h-1'}],['path',{d:'M9 14h2'}],['path',{d:'M9 12a2 2 0 0 1-2-2V6h6v4a2 2 0 0 1-2 2Z'}],['path',{d:'M12 6V3a1 1 0 0 0-1-1H9a1 1 0 0 0-1 1v3'}]],
    milestone: [['path',{d:'M18 6H5a2 2 0 0 0-2 2v3a2 2 0 0 0 2 2h13l4-3.5L18 6Z'}],['path',{d:'M12 13v8M12 3v3'}]],
    monitor: [['rect',{x:'2',y:'3',width:'20',height:'14',rx:'2'}],['path',{d:'M8 21h8M12 17v4'}]],
    moon: [['path',{d:'M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z'}]],
    network: [['rect',{x:'16',y:'16',width:'6',height:'6',rx:'1'}],['rect',{x:'2',y:'16',width:'6',height:'6',rx:'1'}],['rect',{x:'9',y:'2',width:'6',height:'6',rx:'1'}],['path',{d:'M5 16v-3h14v3M12 8v5'}]],
    package: [['path',{d:'m7.5 4.27 9 5.15'}],['path',{d:'M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z'}],['path',{d:'m3.3 7 8.7 5 8.7-5M12 22V12'}]],
    'pie-chart': [['path',{d:'M21.21 15.89A10 10 0 1 1 8 2.83'}],['path',{d:'M22 12A10 10 0 0 0 12 2v10z'}]],
    pill: [['path',{d:'m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z'}],['path',{d:'m8.5 8.5 7 7'}]],
    play: [['polygon',{points:'6 3 20 12 6 21 6 3'}]],
    plug: [['path',{d:'M12 22v-5'}],['path',{d:'M9 8V2M15 8V2'}],['path',{d:'M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z'}]],
    plus: [['path',{d:'M12 5v14M5 12h14'}]],
    presentation: [['path',{d:'M2 3h20'}],['path',{d:'M21 3v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V3'}],['path',{d:'m7 21 5-5 5 5'}]],
    printer: [['path',{d:'M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2'}],['path',{d:'M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6'}],['rect',{x:'6',y:'14',width:'12',height:'8',rx:'1'}]],
    radar: [['path',{d:'M19.07 4.93A10 10 0 0 0 6.99 3.34'}],['path',{d:'M4 6h.01'}],['path',{d:'M2.29 9.62A10 10 0 1 0 21.31 8.35'}],['path',{d:'M16.24 7.76A6 6 0 1 0 8.23 16.67'}],['path',{d:'M12 18h.01'}],['path',{d:'M17.99 11.66A6 6 0 0 1 15.77 16.67'}],['circle',{cx:'12',cy:'12',r:'2'}],['path',{d:'m13.41 10.59 5.66-5.66'}]],
    'refresh-cw': [['path',{d:'M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8'}],['path',{d:'M21 3v5h-5'}],['path',{d:'M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16'}],['path',{d:'M8 16H3v5'}]],
    rocket: [['path',{d:'M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z'}],['path',{d:'m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z'}]],
    scale: [['path',{d:'m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z'}],['path',{d:'m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z'}],['path',{d:'M7 21h10M12 3v18M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2'}]],
    scan: [['path',{d:'M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2'}]],
    search: [['circle',{cx:'11',cy:'11',r:'8'}],['path',{d:'m21 21-4.3-4.3'}]],
    server: [['rect',{x:'2',y:'2',width:'20',height:'8',rx:'2'}],['rect',{x:'2',y:'14',width:'20',height:'8',rx:'2'}],['path',{d:'M6 6h.01M6 18h.01'}]],
    settings: [['circle',{cx:'12',cy:'12',r:'3'}],['path',{d:'M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z'}]],
    'share-2': [['circle',{cx:'18',cy:'5',r:'3'}],['circle',{cx:'6',cy:'12',r:'3'}],['circle',{cx:'18',cy:'19',r:'3'}],['line',{x1:'8.59',x2:'15.42',y1:'13.51',y2:'17.49'}],['line',{x1:'15.41',x2:'8.59',y1:'6.51',y2:'10.49'}]],
    shield: [['path',{d:'M20 13c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V5l8-3 8 3Z'}]],
    'shield-alert': [['path',{d:'M20 13c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V5l8-3 8 3Z'}],['path',{d:'M12 8v4M12 16h.01'}]],
    'shield-check': [['path',{d:'M20 13c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V5l8-3 8 3Z'}],['path',{d:'m9 12 2 2 4-4'}]],
    sliders: [['line',{x1:'4',x2:'4',y1:'21',y2:'14'}],['line',{x1:'4',x2:'4',y1:'10',y2:'3'}],['line',{x1:'12',x2:'12',y1:'21',y2:'12'}],['line',{x1:'12',x2:'12',y1:'8',y2:'3'}],['line',{x1:'20',x2:'20',y1:'21',y2:'16'}],['line',{x1:'20',x2:'20',y1:'12',y2:'3'}],['line',{x1:'2',x2:'6',y1:'14',y2:'14'}],['line',{x1:'10',x2:'14',y1:'8',y2:'8'}],['line',{x1:'18',x2:'22',y1:'16',y2:'16'}]],
    smartphone: [['rect',{width:'14',height:'20',x:'5',y:'2',rx:'2',ry:'2'}],['path',{d:'M12 18h.01'}]],
    sparkles: [['path',{d:'m12 3-1.5 4.5L6 9l4.5 1.5L12 15l1.5-4.5L18 9l-4.5-1.5L12 3Z'}],['path',{d:'m5 3-.6 1.4L3 5l1.4.6L5 7l.6-1.4L7 5l-1.4-.6L5 3ZM19 17l-.9 2.1L16 20l2.1.9L19 23l.9-2.1L22 20l-2.1-.9L19 17Z'}]],
    stethoscope: [['path',{d:'M6 2v6a4 4 0 0 0 8 0V2M4 2h4M12 2h4'}],['path',{d:'M10 14a5 5 0 0 0 10 0v-1'}],['circle',{cx:'20',cy:'10',r:'2'}]],
    sun: [['circle',{cx:'12',cy:'12',r:'4'}],['path',{d:'M12 2v2M12 20v2m-7.07-15.07 1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41'}]],
    table: [['path',{d:'M12 3v18'}],['rect',{width:'18',height:'18',x:'3',y:'3',rx:'2'}],['path',{d:'M3 9h18M3 15h18'}]],
    target: [['circle',{cx:'12',cy:'12',r:'10'}],['circle',{cx:'12',cy:'12',r:'6'}],['circle',{cx:'12',cy:'12',r:'2'}]],
    terminal: [['polyline',{points:'4 17 10 11 4 5'}],['line',{x1:'12',x2:'20',y1:'19',y2:'19'}]],
    timer: [['line',{x1:'10',x2:'14',y1:'2',y2:'2'}],['line',{x1:'12',x2:'15',y1:'14',y2:'11'}],['circle',{cx:'12',cy:'14',r:'8'}]],
    'trending-down': [['polyline',{points:'22 17 13.5 8.5 8.5 13.5 2 7'}],['polyline',{points:'16 17 22 17 22 11'}]],
    'trending-up': [['polyline',{points:'22 7 13.5 15.5 8.5 10.5 2 17'}],['polyline',{points:'16 7 22 7 22 13'}]],
    'triangle-alert': [['path',{d:'m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z'}],['path',{d:'M12 9v4M12 17h.01'}]],
    trophy: [['path',{d:'M6 9H4.5a2.5 2.5 0 0 1 0-5H6'}],['path',{d:'M18 9h1.5a2.5 2.5 0 0 0 0-5H18'}],['path',{d:'M4 22h16'}],['path',{d:'M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22'}],['path',{d:'M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22'}],['path',{d:'M18 2H6v7a6 6 0 0 0 12 0V2Z'}]],
    unlock: [['rect',{width:'18',height:'11',x:'3',y:'11',rx:'2',ry:'2'}],['path',{d:'M7 11V7a5 5 0 0 1 9.9-1'}]],
    user: [['circle',{cx:'12',cy:'8',r:'4'}],['path',{d:'M4 22a8 8 0 0 1 16 0'}]],
    'user-check': [['path',{d:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2'}],['circle',{cx:'9',cy:'7',r:'4'}],['polyline',{points:'16 11 18 13 22 9'}]],
    users: [['path',{d:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2'}],['circle',{cx:'9',cy:'7',r:'4'}],['path',{d:'M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8'}]],
    'wand-2': [['path',{d:'m21.64 3.64-1.28-1.28a1.21 1.21 0 0 0-1.72 0L2.36 18.64a1.21 1.21 0 0 0 0 1.72l1.28 1.28a1.2 1.2 0 0 0 1.72 0L21.64 5.36a1.2 1.2 0 0 0 0-1.72Z'}],['path',{d:'m14 7 3 3'}]],
    workflow: [['rect',{x:'3',y:'3',width:'6',height:'6',rx:'1'}],['rect',{x:'15',y:'15',width:'6',height:'6',rx:'1'}],['path',{d:'M9 6h6a3 3 0 0 1 3 3v6M15 18H9a3 3 0 0 1-3-3V9'}]],
    wrench: [['path',{d:'M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z'}]],
    x: [['path',{d:'M18 6 6 18M6 6l12 12'}]],
    'x-circle': [['circle',{cx:'12',cy:'12',r:'10'}],['path',{d:'m15 9-6 6M9 9l6 6'}]],
    zap: [['path',{d:'M13 2 3 14h9l-1 8 10-12h-9l1-8Z'}]]
  };

  const fallback = [['circle',{cx:'12',cy:'12',r:'9'}],['path',{d:'M8 12h8M12 8v8'}]];
  const ns = 'http://www.w3.org/2000/svg';

  function createIcons(options) {
    const opts = (options && typeof options === 'object') ? options : {};
    const root = opts.root || document;
    root.querySelectorAll('[data-lucide]').forEach(node => {
      if (node.dataset.lucideRendered === 'true') return;
      const name = (node.getAttribute('data-lucide') || '').trim().toLowerCase();
      const hasIcon = Object.prototype.hasOwnProperty.call(N, name);
      const svg = document.createElementNS(ns, 'svg');
      for (const attr of node.attributes) {
        if (!['data-lucide','data-lucide-rendered'].includes(attr.name) && !/^on/i.test(attr.name)) {
          svg.setAttribute(attr.name, attr.value);
        }
      }
      if (opts.attrs && typeof opts.attrs === 'object') {
        Object.entries(opts.attrs).forEach(([key, value]) => {
          if (/^on/i.test(key)) return;
          if (key === 'class') {
            String(value || '').split(/\s+/).filter(Boolean).forEach(cls => svg.classList.add(cls));
          } else {
            svg.setAttribute(key, value);
          }
        });
      }
      svg.setAttribute('data-lucide', name);
      svg.dataset.lucideRendered = 'true';
      if (!hasIcon) svg.dataset.lucideFallback = 'true';
      svg.setAttribute('viewBox', '0 0 24 24');
      if (!svg.hasAttribute('fill')) svg.setAttribute('fill', 'none');
      svg.setAttribute('stroke', svg.getAttribute('stroke') || 'currentColor');
      svg.setAttribute('stroke-width', svg.getAttribute('stroke-width') || '2');
      svg.setAttribute('stroke-linecap', 'round');
      svg.setAttribute('stroke-linejoin', 'round');
      const safeName = name.replace(/[^a-zA-Z0-9_-]/g, '-') || 'fallback';
      svg.classList.add('lucide', `lucide-${safeName}`);
      if (!node.hasAttribute('aria-label') && !node.hasAttribute('aria-labelledby')) {
        svg.setAttribute('aria-hidden', 'true');
      }
      (hasIcon ? N[name] : fallback).forEach(([tag, attrs]) => {
        const child = document.createElementNS(ns, tag);
        Object.entries(attrs).forEach(([key,value]) => child.setAttribute(key, value));
        svg.appendChild(child);
      });
      node.replaceWith(svg);
    });
  }

  global.lucide = {
    createIcons,
    icons: Object.freeze({...N}),
    iconNames: Object.freeze(Object.keys(N))
  };
})(window);
