import 'dart:convert';
import 'dart:io' show Platform;
import 'dart:ui' show PlatformDispatcher;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_recognition_error.dart';
import 'package:speech_to_text/speech_recognition_result.dart';
import 'package:speech_to_text/speech_to_text.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:webview_flutter_android/webview_flutter_android.dart';
import 'package:webview_flutter_wkwebview/webview_flutter_wkwebview.dart';

import '../core/config.dart';
import '../core/motion.dart';
import 'disclosure.dart';

/// The BOS web app, full screen, with the phone's microphone, voice and (Android) payment capture behind it.
class WebShell extends StatefulWidget {
  const WebShell({super.key});

  @override
  State<WebShell> createState() => _WebShellState();
}

class _WebShellState extends State<WebShell> with WidgetsBindingObserver {
  static const _payments = MethodChannel('bos/payments');
  late final WebViewController _web;
  final SpeechToText _stt = SpeechToText();
  final FlutterTts _tts = FlutterTts();
  String _bridge = '';
  bool _sttReady = false;
  int? _sttSession;
  bool _sttEnded = true;
  int? _ttsId;
  bool _loading = true;
  bool _failed = false;

  Uri get _home => Uri.parse('$kApiBase/app/?native=1');
  // a release build that still points at the emulator's laptop address can never work on a real phone
  bool get _misconfigured => kReleaseMode && kApiBase.contains('10.0.2.2');

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _web = _makeController();
    _setUpVoice();
    rootBundle.loadString('assets/bridge.js').then((s) {
      _bridge = s;
      _web.loadRequest(_home);
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _tts.stop();
    _stt.cancel();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _pushPayState();                      // the owner may have changed notification access in Settings
    } else if (state == AppLifecycleState.paused) {
      _tts.stop();
      _stt.cancel();
    }
  }

  WebViewController _makeController() {
    late final PlatformWebViewControllerCreationParams params;
    if (WebViewPlatform.instance is WebKitWebViewPlatform) {
      params = WebKitWebViewControllerCreationParams(
          allowsInlineMediaPlayback: true, mediaTypesRequiringUserAction: const <PlaybackMediaTypes>{});
    } else {
      params = const PlatformWebViewControllerCreationParams();
    }
    final c = WebViewController.fromPlatformCreationParams(params)
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setBackgroundColor(const Color(0xFF0B0B0E))
      ..addJavaScriptChannel('BOSNativeChannel', onMessageReceived: (m) => _onMessage(m.message))
      ..setNavigationDelegate(NavigationDelegate(
        onPageStarted: (_) => setState(() { _loading = true; _failed = false; }),
        onPageFinished: (_) async {
          // a failure here must never leave the splash up for good: the page itself is already loaded
          try {
            await _web.runJavaScript(_bridge);
            await _pushVoices();
            await _pushPayState();
          } catch (e) {
            debugPrint('BOS bridge: $e');
          } finally {
            if (mounted) setState(() => _loading = false);
          }
        },
        onWebResourceError: (e) {
          if (e.isForMainFrame ?? true) setState(() => _failed = true);
        },
        onNavigationRequest: (req) {
          if (req.url.startsWith(kApiBase)) return NavigationDecision.navigate;
          launchUrl(Uri.parse(req.url), mode: LaunchMode.externalApplication);
          return NavigationDecision.prevent;
        },
      ));
    if (c.platform is AndroidWebViewController) {
      AndroidWebViewController.enableDebugging(kDebugMode);
      (c.platform as AndroidWebViewController).setMediaPlaybackRequiresUserGesture(false);
    }
    return c;
  }

  // ------------------------------------------------------------------ messages from the web app
  Future<void> _onMessage(String raw) async {
    final Map<String, dynamic> m;
    try {
      m = jsonDecode(raw) as Map<String, dynamic>;
    } catch (_) {
      return;
    }
    switch (m['t']) {
      case 'stt.start':
        await _listen(m['sid'] as int, (m['lang'] as String?) ?? 'en-IN');
      case 'stt.stop':
        await _stt.stop();
      case 'stt.abort':
        await _stt.cancel();
        _sttEnd();
      case 'tts.speak':
        await _speak(m['tid'] as int, (m['text'] as String?) ?? '', (m['lang'] as String?) ?? 'en-IN',
            ((m['rate'] as num?) ?? 1).toDouble());
      case 'tts.stop':
        await _tts.stop();
        _ttsDone('end');
      case 'pay.capture':
        final state = await _capture((m['kind'] as String?) ?? 'sms', m['on'] == true,
            (m['words'] as Map?)?.cast<String, dynamic>() ?? const {});
        _reply(m['id'] as int, state);
      case 'pay.link':
        _reply(m['id'] as int, await _call('link', {'url': m['url']}));
      case 'pay.unlink':
        _reply(m['id'] as int, await _call('unlink'));
      case 'open':
        final url = m['url'] as String?;
        if (url != null) await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
      default:
        break;
    }
  }

  void _js(String code) => _web.runJavaScript(code).catchError((_) {});
  void _reply(int id, Object? value) => _js('window.__bosReply && window.__bosReply($id, ${jsonEncode(value)})');

  // ------------------------------------------------------------------ voice in
  Future<void> _listen(int session, String lang) async {
    if (!_sttReady) {
      _sttReady = await _stt.initialize(onStatus: _onSttStatus, onError: _onSttError);
    }
    _sttSession = session;
    _sttEnded = false;
    if (!_sttReady) {
      _sr({'type': 'error', 'error': 'not-allowed'});
      _sttEnd();
      return;
    }
    final locale = lang.replaceAll('-', '_');
    await _stt.listen(
      onResult: (SpeechRecognitionResult r) =>
          _sr({'type': 'result', 'text': r.recognizedWords, 'final': r.finalResult, 'confidence': r.confidence}),
      localeId: locale,
      listenFor: const Duration(seconds: 60),
      pauseFor: const Duration(seconds: 4),
      listenOptions: SpeechListenOptions(partialResults: true, listenMode: ListenMode.dictation, cancelOnError: true),
    );
  }

  void _onSttStatus(String s) {
    if (s == SpeechToText.doneStatus || s == SpeechToText.notListeningStatus) _sttEnd();
  }

  void _onSttError(SpeechRecognitionError e) {
    final msg = e.errorMsg;
    final code = msg.contains('permission') ? 'not-allowed' : msg.contains('network') ? 'network' : msg.contains('language') ? 'language-not-supported' : 'no-speech';
    _sr({'type': 'error', 'error': code});
    _sttEnd();
  }

  void _sr(Map<String, Object?> ev) {
    final s = _sttSession;
    if (s != null) _js('window.__bosSR && window.__bosSR($s, ${jsonEncode(ev)})');
  }

  void _sttEnd() {
    if (_sttEnded) return;
    _sttEnded = true;
    _sr({'type': 'end'});
  }

  // ------------------------------------------------------------------ voice out
  void _setUpVoice() {
    _tts.setStartHandler(() { final id = _ttsId; if (id != null) _js('window.__bosTTS && window.__bosTTS($id, "start")'); });
    _tts.setCompletionHandler(() => _ttsDone('end'));
    _tts.setCancelHandler(() => _ttsDone('end'));
    _tts.setErrorHandler((_) => _ttsDone('error'));
    if (!kIsWeb && Platform.isIOS) {
      _tts.setSharedInstance(true);
      _tts.setIosAudioCategory(IosTextToSpeechAudioCategory.playback, [IosTextToSpeechAudioCategoryOptions.mixWithOthers]);
    }
  }

  Future<void> _speak(int id, String text, String lang, double rate) async {
    _ttsId = id;
    await _tts.setLanguage(lang);
    await _tts.setSpeechRate((0.5 * rate).clamp(0.2, 0.9));   // 0.5 is a normal pace on both platforms
    await _tts.awaitSpeakCompletion(false);
    final r = await _tts.speak(text);
    if (r != 1 && r != null && r != true) _ttsDone('error');
  }

  void _ttsDone(String how) {
    final id = _ttsId;
    if (id == null) return;
    _ttsId = null;
    _js('window.__bosTTS && window.__bosTTS($id, "$how")');
  }

  Future<void> _pushVoices() async {
    try {
      final langs = (await _tts.getLanguages as List).map((e) => e.toString().replaceAll('_', '-')).toList();
      _js('window.__bosVoices && window.__bosVoices(${jsonEncode(langs)})');
    } catch (_) {}
  }

  // ------------------------------------------------------------------ UPI payment capture (Android)
  Future<Map<String, Object?>> _call(String method, [Map<String, Object?>? args]) async {
    try {
      final r = await _payments.invokeMethod<Map>(method, args);
      return (r ?? const {}).cast<String, Object?>();
    } on MissingPluginException {
      return {'platform': Platform.isIOS ? 'ios' : 'other', 'capture': false};
    } on PlatformException catch (e) {
      return {'platform': 'android', 'capture': true, 'error': e.message};
    }
  }

  Future<Map<String, Object?>> _capture(String kind, bool on, Map<String, dynamic> words) async {
    if (on && mounted) {
      final agreed = await showDisclosure(context, words, kind);
      if (!agreed) return _call('state');
    }
    return _call(kind == 'sms' ? 'sms' : 'notifications', {'on': on});
  }

  Future<void> _pushPayState() async {
    final s = await _call('state');
    _js('window.__bosState && window.__bosState(${jsonEncode(s)})');
  }

  // ------------------------------------------------------------------ screen
  Future<void> _back() async {
    final r = await _web.runJavaScriptReturningResult('window.__bosBack ? window.__bosBack() : false').catchError((_) => false);
    if (r.toString() == 'true') return;
    if (await _web.canGoBack()) {
      await _web.goBack();
    } else {
      await SystemNavigator.pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) { if (!didPop) _back(); },
      child: Scaffold(
        body: SafeArea(
          child: Stack(children: [
            WebViewWidget(controller: _web),
            // the splash fades away instead of vanishing (and simply disappears when animations are off)
            IgnorePointer(
              ignoring: !(_loading && !_failed),
              child: AnimatedOpacity(
                opacity: _loading && !_failed ? 1 : 0,
                duration: Motion.off(context) ? Duration.zero : Motion.slow,
                curve: Motion.out,
                child: const _Splash(),
              ),
            ),
            if (_misconfigured) const _Offline(onRetry: null, misconfigured: true)
            else if (_failed) _Offline(onRetry: () { setState(() => _failed = false); _web.loadRequest(_home); }),
          ]),
        ),
      ),
    );
  }
}

class _Splash extends StatelessWidget {
  const _Splash();
  @override
  Widget build(BuildContext context) {
    final still = Motion.off(context);
    return Container(
      color: const Color(0xFF0B0B0E),
      alignment: Alignment.center,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: still ? 1 : 0, end: 1),
        duration: still ? Duration.zero : Motion.slow,
        curve: Motion.spring,
        builder: (_, v, child) => Opacity(opacity: v.clamp(0, 1), child: Transform.scale(scale: 0.85 + 0.15 * v, child: child)),
        child: const Text('bos', style: TextStyle(fontSize: 44, fontWeight: FontWeight.w800, color: Colors.white)),
      ),
    );
  }
}

/// The two sentences this screen shows before the web app (and its translations) has loaded, in the phone's language.
const _offlineText = <String, List<String>>{
  'en': ['BOS needs the internet to open.\nPayments that arrive meanwhile are kept on this phone and sent later.', 'Try again'],
  'hi': ['BOS खोलने के लिए इंटरनेट चाहिए।\nइस बीच आए भुगतान इसी फ़ोन में रखे जाएँगे और बाद में भेजे जाएँगे।', 'फिर कोशिश करें'],
  'kn': ['BOS ತೆರೆಯಲು ಇಂಟರ್ನೆಟ್ ಬೇಕು.\nಈ ಮಧ್ಯೆ ಬರುವ ಪಾವತಿಗಳನ್ನು ಈ ಫೋನ್‌ನಲ್ಲೇ ಇಟ್ಟು ನಂತರ ಕಳುಹಿಸಲಾಗುತ್ತದೆ.', 'ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ'],
  'ta': ['BOS திறக்க இணையம் தேவை.\nஇடையில் வரும் பணம் இந்த போனிலேயே வைக்கப்பட்டு பின்னர் அனுப்பப்படும்.', 'மீண்டும் முயலுங்கள்'],
  'te': ['BOS తెరవడానికి ఇంటర్నెట్ కావాలి.\nఈలోగా వచ్చే చెల్లింపులు ఈ ఫోన్‌లోనే ఉంచి తర్వాత పంపుతాం.', 'మళ్ళీ ప్రయత్నించండి'],
  'ml': ['BOS തുറക്കാൻ ഇന്റർനെറ്റ് വേണം.\nഇതിനിടെ വരുന്ന പേയ്മെന്റുകൾ ഈ ഫോണിൽ സൂക്ഷിച്ച് പിന്നീട് അയയ്ക്കും.', 'വീണ്ടും ശ്രമിക്കൂ'],
  'mr': ['BOS उघडण्यासाठी इंटरनेट हवे.\nदरम्यान आलेली पेमेंट्स याच फोनवर ठेवून नंतर पाठवली जातील.', 'पुन्हा प्रयत्न करा'],
  'bn': ['BOS খুলতে ইন্টারনেট লাগবে।\nএর মধ্যে আসা পেমেন্ট এই ফোনেই রাখা হবে, পরে পাঠানো হবে।', 'আবার চেষ্টা করুন'],
};

class _Offline extends StatelessWidget {
  const _Offline({required this.onRetry, this.misconfigured = false});
  final VoidCallback? onRetry;
  final bool misconfigured;
  @override
  Widget build(BuildContext context) {
    final code = Localizations.maybeLocaleOf(context)?.languageCode ?? PlatformDispatcher.instance.locale.languageCode;
    final words = _offlineText[code] ?? _offlineText['en']!;
    final still = Motion.off(context);
    return Container(
      color: const Color(0xFF0B0B0E),
      padding: const EdgeInsets.all(32),
      alignment: Alignment.center,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: still ? 1 : 0, end: 1),
        duration: still ? Duration.zero : Motion.base,
        curve: Motion.out,
        builder: (_, v, child) => Opacity(opacity: v, child: Transform.translate(offset: Offset(0, 16 * (1 - v)), child: child)),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Icon(misconfigured ? Icons.settings_suggest_rounded : Icons.wifi_off_rounded, size: 48, color: const Color(0xFFC5F36B)),
          const SizedBox(height: 16),
          Text(misconfigured
                  ? 'This build has no server address.\nRebuild with --dart-define=BOS_API=https://your-bos-server'
                  : words[0],
              textAlign: TextAlign.center, style: const TextStyle(height: 1.5)),
          const SizedBox(height: 20),
          if (onRetry != null) FilledButton(onPressed: onRetry, child: Text(words[1])),
        ]),
      ),
    );
  }
}
