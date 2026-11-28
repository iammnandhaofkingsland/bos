import 'dart:convert';

import 'package:flutter/services.dart' show rootBundle;

/// The eight BOS languages, with the locale each one uses for speech in and out.
class Lang {
  final String code, native, short, speechLocale, ttsLocale;
  const Lang(this.code, this.native, this.short, this.speechLocale, this.ttsLocale);
}

const List<Lang> kLanguages = [
  Lang('en', 'English', 'EN', 'en_IN', 'en-IN'),
  Lang('hi', 'हिन्दी', 'हि', 'hi_IN', 'hi-IN'),
  Lang('kn', 'ಕನ್ನಡ', 'ಕ', 'kn_IN', 'kn-IN'),
  Lang('ta', 'தமிழ்', 'த', 'ta_IN', 'ta-IN'),
  Lang('te', 'తెలుగు', 'తె', 'te_IN', 'te-IN'),
  Lang('ml', 'മലയാളം', 'മ', 'ml_IN', 'ml-IN'),
  Lang('mr', 'मराठी', 'म', 'mr_IN', 'mr-IN'),
  Lang('bn', 'বাংলা', 'বা', 'bn_IN', 'bn-IN'),
];

Lang langOf(String code) => kLanguages.firstWhere((l) => l.code == code, orElse: () => kLanguages.first);

/// UI strings, shared with the web console (shared/ui_strings.json).
class L10n {
  static Map<String, Map<String, String>> _s = {};

  static Future<void> load() async {
    final raw = jsonDecode(await rootBundle.loadString('assets/i18n.json')) as Map<String, dynamic>;
    _s = raw.map((lang, v) => MapEntry(lang, (v as Map<String, dynamic>).map((k, s) => MapEntry(k, '$s'))));
  }

  static String t(String lang, String key, [Map<String, Object?> p = const {}]) {
    var s = _s[lang]?[key] ?? _s['en']?[key] ?? key;
    p.forEach((k, v) => s = s.replaceAll('{$k}', '${v ?? ''}'));
    return s;
  }
}
