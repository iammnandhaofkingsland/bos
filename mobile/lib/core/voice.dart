import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_recognition_error.dart';
import 'package:speech_to_text/speech_recognition_result.dart';
import 'package:speech_to_text/speech_to_text.dart';

/// Speech in and out on the phone itself: Android's recogniser and voices, no audio leaves the device.
/// Wispr Flow needs no code here: its bubble types into the command field like a keyboard.
class Voice {
  final SpeechToText _stt = SpeechToText();
  final FlutterTts _tts = FlutterTts();
  bool _ready = false;
  String? lastError;

  bool get isListening => _stt.isListening;

  Future<bool> init() async {
    if (_ready) return true;
    try {
      _ready = await _stt.initialize(
        onError: (SpeechRecognitionError e) => lastError = e.errorMsg,
        onStatus: (String s) {},
      );
    } catch (e) {
      lastError = '$e';
      _ready = false;
    }
    return _ready;
  }

  /// Streams words as they are heard; [onWords] gets done=true once with the final text.
  Future<bool> listen({required String localeId, required void Function(String words, bool done) onWords}) async {
    if (!await init()) return false;
    await _stt.listen(
      onResult: (SpeechRecognitionResult r) => onWords(r.recognizedWords, r.finalResult),
      localeId: localeId,
      listenFor: const Duration(seconds: 30),
      pauseFor: const Duration(seconds: 3),
      listenOptions: SpeechListenOptions(partialResults: true, cancelOnError: true, listenMode: ListenMode.dictation),
    );
    return true;
  }

  Future<void> stop() async {
    if (_stt.isListening) await _stt.stop();
  }

  Future<void> speak(String text, String bcp47) async {
    if (text.trim().isEmpty) return;
    try {
      await _tts.stop();
      await _tts.setLanguage(bcp47);
      await _tts.setSpeechRate(0.5);
      await _tts.speak(text);
    } catch (_) {
      // a phone without that language's voice stays silent; the reply is on screen anyway
    }
  }

  Future<void> silence() async {
    try {
      await _tts.stop();
    } catch (_) {}
  }
}

/// Tells dictation from typing. Wispr Flow and other dictation tools insert a whole phrase at once;
/// a keyboard adds a character or two at a time.
class InputChannel {
  int _lastLength = 0;
  bool dictated = false;

  void onChanged(String value) {
    if (value.isEmpty) {
      dictated = false;
    } else if (value.length - _lastLength >= 8) {
      dictated = true;
    }
    _lastLength = value.length;
  }

  String take() {
    final c = dictated ? 'wispr' : 'text';
    dictated = false;
    _lastLength = 0;
    return c;
  }
}
