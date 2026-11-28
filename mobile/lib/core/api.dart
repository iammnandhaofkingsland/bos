import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'config.dart';

class ApiError implements Exception {
  final int status;
  final String message;
  ApiError(this.status, this.message);
  @override
  String toString() => message;
}

typedef Json = Map<String, dynamic>;

enum _Refresh { ok, signOut, network }

/// Thin client for the BOS API. Holds the tokens and the current business, refreshes once on 401.
class Api {
  Api({this.base = kApiBase});

  final String base;
  String? accessToken;
  String? refreshToken;
  String? businessId;
  void Function(String access, String refresh)? onTokens;
  void Function()? onSignedOut;

  final http.Client _http = http.Client();
  static const _timeout = Duration(seconds: 20);

  Map<String, String> _headers({bool withBusiness = true}) => {
        'Content-Type': 'application/json',
        if (accessToken != null) 'Authorization': 'Bearer $accessToken',
        if (withBusiness && businessId != null) 'X-Business-Id': businessId!,
      };

  Future<Json> get(String path, {bool withBusiness = true}) =>
      _send(() => _http.get(Uri.parse('$base$path'), headers: _headers(withBusiness: withBusiness)));

  Future<Json> post(String path, [Object? body, bool withBusiness = true]) => _send(() => _http.post(
      Uri.parse('$base$path'),
      headers: _headers(withBusiness: withBusiness),
      body: jsonEncode(body ?? const {})));

  Future<Json> patch(String path, Object body) =>
      _send(() => _http.patch(Uri.parse('$base$path'), headers: _headers(withBusiness: false), body: jsonEncode(body)));

  Future<Json> _send(Future<http.Response> Function() call, {bool retried = false}) async {
    http.Response r;
    try {
      r = await call().timeout(_timeout);
    } on TimeoutException {
      throw ApiError(0, 'The server took too long to answer. Check your internet and try again.');
    } catch (_) {
      throw ApiError(0, 'Cannot reach BOS. Check your internet and try again.');
    }
    if (r.statusCode == 401 && !retried && refreshToken != null) {
      final how = await _refreshOnce();
      if (how == _Refresh.ok) return _send(call, retried: true);
      if (how == _Refresh.network) throw ApiError(0, 'Cannot reach BOS. Check your internet and try again.');
      onSignedOut?.call();
    }
    final text = utf8.decode(r.bodyBytes);
    Json data;
    try {
      final decoded = text.isEmpty ? <String, dynamic>{} : jsonDecode(text);
      data = decoded is Map<String, dynamic> ? decoded : <String, dynamic>{'items': decoded};
    } catch (_) {
      data = <String, dynamic>{'detail': text};
    }
    if (r.statusCode >= 400) {
      final d = data['detail'];
      throw ApiError(r.statusCode, d is String ? d : 'Something went wrong (${r.statusCode}).');
    }
    return data;
  }

  /// Several screens hit an expired session at once: they all wait on ONE refresh. (Each refresh revokes the old
  /// token, so two in parallel would sign the owner out.)
  Future<_Refresh>? _refreshing;
  Future<_Refresh> _refreshOnce() => _refreshing ??= _refresh().whenComplete(() => _refreshing = null);

  Future<_Refresh> _refresh() async {
    try {
      final r = await _http
          .post(Uri.parse('$base/v1/auth/refresh'),
              headers: {'Content-Type': 'application/json'}, body: jsonEncode({'refresh_token': refreshToken}))
          .timeout(_timeout);
      if (r.statusCode == 401) return _Refresh.signOut;
      if (r.statusCode != 200) return _Refresh.network;
      final j = jsonDecode(utf8.decode(r.bodyBytes)) as Json;
      accessToken = j['access_token'] as String?;
      refreshToken = j['refresh_token'] as String?;
      if (accessToken != null && refreshToken != null) onTokens?.call(accessToken!, refreshToken!);
      return accessToken != null ? _Refresh.ok : _Refresh.signOut;
    } catch (_) {
      return _Refresh.network;       // offline is not "signed out"
    }
  }
}
