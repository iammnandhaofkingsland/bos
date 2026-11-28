import 'dart:convert';
import 'dart:io' show Platform;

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
          await _web.runJavaScript(_bridge);
          await _pushVoices();
          await _pushPayState();
          if (mounted) setState(() => _loading = false);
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
            if (_loading && !_failed) const _Splash(),
            if (_failed) _Offline(onRetry: () { setState(() => _failed = false); _web.loadRequest(_home); }),
          ]),
        ),
      ),
    );
  }
}

class _Splash extends StatelessWidget {
  const _Splash();
  @override
  Widget build(BuildContext context) => Container(
        color: const Color(0xFF0B0B0E),
        alignment: Alignment.center,
        child: const Text('bos', style: TextStyle(fontSize: 44, fontWeight: FontWeight.w800, color: Colors.white)),
      );
}

class _Offline extends StatelessWidget {
  const _Offline({required this.onRetry});
  final VoidCallback onRetry;
  @override
  Widget build(BuildContext context) => Container(
        color: const Color(0xFF0B0B0E),
        padding: const EdgeInsets.all(32),
        alignment: Alignment.center,
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.wifi_off_rounded, size: 48, color: Color(0xFFC5F36B)),
          const SizedBox(height: 16),
          const Text('BOS needs the internet to open.\nPayments that arrive meanwhile are kept on this phone and sent later.',
              textAlign: TextAlign.center, style: TextStyle(height: 1.5)),
          const SizedBox(height: 20),
          FilledButton(onPressed: onRetry, child: const Text('Try again')),
        ]),
      );
}
