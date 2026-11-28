import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'format.dart';
import 'l10n.dart';

/// One business the user belongs to.
class Biz {
  final String id, name, type, role;
  Biz(this.id, this.name, this.type, this.role);
  factory Biz.fromJson(Json j) => Biz('${j['id']}', '${j['name']}', '${j['type']}', '${j['role'] ?? 'owner'}');
}

/// App-wide state: who is signed in, which business is open, which language, plus the KPI strip.
class Session extends ChangeNotifier {
  Session(this.api);

  final Api api;
  SharedPreferences? _prefs;

  String lang = 'en';
  bool speakReplies = true;
  bool ready = false;
  Json? user;
  List<Biz> businesses = [];
  String? bizId;
  Json? meta;
  Json? kpis;               // dashboard summary, refreshed after every command
  int dataVersion = 0;      // bumps when books change, so screens reload

  bool get signedIn => api.accessToken != null && user != null;
  Biz? get biz {
    for (final b in businesses) {
      if (b.id == bizId) return b;
    }
    return businesses.isEmpty ? null : businesses.first;
  }
  String t(String key, [Map<String, Object?> p = const {}]) => L10n.t(lang, key, p);

  Future<void> start() async {
    _prefs = await SharedPreferences.getInstance();
    lang = _prefs!.getString('lang') ?? 'en';
    speakReplies = _prefs!.getBool('speak') ?? true;
    api.accessToken = _prefs!.getString('access');
    api.refreshToken = _prefs!.getString('refresh');
    bizId = _prefs!.getString('biz');
    api.onTokens = (a, r) {
      _prefs?.setString('access', a);
      _prefs?.setString('refresh', r);
    };
    api.onSignedOut = signOut;
    try {
      meta = await api.get('/v1/meta', withBusiness: false);
    } catch (_) {}
    if (api.accessToken != null) {
      try {
        final me = await api.get('/v1/me', withBusiness: false);
        _takeMe(me);
      } on ApiError catch (e) {
        if (e.status == 401 || e.status == 403) await _clearTokens();   // a network failure keeps the sign-in
      } catch (_) {}
    }
    ready = true;
    notifyListeners();
  }

  void _takeMe(Json me) {
    user = me['user'] as Json?;
    businesses = ((me['businesses'] as List?) ?? []).map((b) => Biz.fromJson(b as Json)).toList();
    if (businesses.isNotEmpty && !businesses.any((b) => b.id == bizId)) bizId = businesses.first.id;
    api.businessId = bizId;
    if (bizId != null) _prefs?.setString('biz', bizId!);
  }

  Future<void> setLang(String code) async {
    lang = code;
    await _prefs?.setString('lang', code);
    if (signedIn) {
      try {
        await api.patch('/v1/me', {'preferred_language': code});
      } catch (_) {}
    }
    notifyListeners();
  }

  Future<void> setSpeak(bool v) async {
    speakReplies = v;
    await _prefs?.setBool('speak', v);
    notifyListeners();
  }

  /// Returns the dev OTP when the server is in demo mode, else null.
  Future<String?> requestOtp(String phone) async {
    final r = await api.post('/v1/auth/otp/request', {'phone': phone}, false);
    return r['dev_otp'] as String?;
  }

  Future<void> verifyOtp(String phone, String otp) async {
    final r = await api.post('/v1/auth/otp/verify', {'phone': phone, 'otp': otp, 'language': lang}, false);
    api.accessToken = r['access_token'] as String?;
    api.refreshToken = r['refresh_token'] as String?;
    await _prefs?.setString('access', api.accessToken ?? '');
    await _prefs?.setString('refresh', api.refreshToken ?? '');
    _takeMe(r);
    notifyListeners();
  }

  Future<void> createBusiness(String name, String type, bool sample) async {
    final r = await api.post('/v1/businesses', {'name': name, 'type': type, 'language': lang, 'sample_data': sample}, false);
    final b = Biz.fromJson(r['business'] as Json);
    businesses = [...businesses, b];
    await switchTo(b.id);
  }

  Future<void> openDemoBusinesses() async {
    await api.post('/v1/demo/bootstrap', {}, false);
    _takeMe(await api.get('/v1/me', withBusiness: false));
    notifyListeners();
  }

  Future<void> switchTo(String id) async {
    bizId = id;
    api.businessId = id;
    kpis = null;
    await _prefs?.setString('biz', id);
    dataVersion++;
    notifyListeners();
  }

  void updateKpis(Json? k) {
    if (k == null) return;
    kpis = k;
    dataVersion++;
    notifyListeners();
  }

  Future<void> refreshKpis() async {
    try {
      final d = await api.get('/v1/dashboard?lang=$lang');
      kpis = d['summary'] as Json?;
      notifyListeners();
    } catch (_) {}
  }

  Future<void> signOut() async {
    final rt = api.refreshToken;
    if (rt != null) {
      try {
        await api.post('/v1/auth/logout', {'refresh_token': rt}, false);
      } catch (_) {}
    }
    await _clearTokens();
    user = null;
    businesses = [];
    bizId = null;
    kpis = null;
    notifyListeners();
  }

  Future<void> _clearTokens() async {
    api.accessToken = null;
    api.refreshToken = null;
    api.businessId = null;
    await _prefs?.remove('access');
    await _prefs?.remove('refresh');
    await _prefs?.remove('biz');
  }

  String typeLabel(String type) => t('bt_$type');
  double kpi(String k) => asDouble(kpis?[k]);
}

/// Lets any widget reach the session and rebuild when it changes.
class SessionScope extends InheritedNotifier<Session> {
  const SessionScope({super.key, required Session session, required super.child}) : super(notifier: session);

  static Session of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<SessionScope>()!.notifier!;
  static Session read(BuildContext context) => context.getInheritedWidgetOfExactType<SessionScope>()!.notifier!;
}
