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
      if (await _refresh()) return _send(call, retried: true);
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

  Future<bool> _refresh() async {
    try {
      final r = await _http
          .post(Uri.parse('$base/v1/auth/refresh'),
              headers: {'Content-Type': 'application/json'}, body: jsonEncode({'refresh_token': refreshToken}))
          .timeout(_timeout);
      if (r.statusCode != 200) return false;
      final j = jsonDecode(utf8.decode(r.bodyBytes)) as Json;
      accessToken = j['access_token'] as String?;
      refreshToken = j['refresh_token'] as String?;
      if (accessToken != null && refreshToken != null) onTokens?.call(accessToken!, refreshToken!);
      return accessToken != null;
    } catch (_) {
      return false;
    }
  }
}
