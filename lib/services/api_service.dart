
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

class ApiService {
  static const String _configuredBaseUrl =
      String.fromEnvironment('API_BASE_URL');

  static final Uri _baseUri = _parseBaseUri(_configuredBaseUrl);

  static Uri _parseBaseUri(String value) {
    final trimmed = value.trim();
    if (trimmed.isEmpty) {
      throw StateError(
        'API_BASE_URL is not configured. Run Flutter with '
        '--dart-define=API_BASE_URL=https://your-backend.onrender.com.',
      );
    }

    final parsed = Uri.tryParse(trimmed);
    if (parsed == null ||
        !parsed.hasAuthority ||
        parsed.host.isEmpty ||
        !{'http', 'https'}.contains(parsed.scheme) ||
        parsed.hasQuery ||
        parsed.hasFragment) {
      throw StateError(
        'API_BASE_URL must be a valid http:// or https:// server URL '
        'without a query string or fragment.',
      );
    }

    var path = parsed.path.replaceFirst(RegExp(r'/+$'), '');
    if (path == '/api') {
      path = '';
    }
    return parsed.replace(path: path);
  }

  static Uri _requestUri(String endpoint) {
    final normalizedEndpoint = endpoint.startsWith('/')
        ? endpoint
        : '/$endpoint';
    return _baseUri.resolve(normalizedEndpoint);
  }

  // AI generation and place discovery can take longer than normal requests.
  static const Duration postTimeout = Duration(minutes: 4);
  static const Duration getTimeout = Duration(seconds: 30);

  Future<Map<String, dynamic>> post(
    String endpoint,
    Map<String, dynamic> body,
  ) async {
    final uri = _requestUri(endpoint);
    late http.Response response;

    try {
      response = await http
          .post(
            uri,
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
            },
            body: jsonEncode(body),
          )
          .timeout(postTimeout);
    } on TimeoutException {
      throw Exception(
        'The server is taking too long to generate your trip. '
        'Please try again.',
      );
    } on SocketException {
      throw Exception(
        'Unable to connect to the server. Check your internet connection '
        'and confirm the backend URL is available.',
      );
    } on http.ClientException {
      throw Exception(
        'Network error while connecting to the server. Please try again.',
      );
    } catch (e) {
      throw Exception('Unable to connect to server: $e');
    }

    return _handleResponse(response);
  }

  Future<Map<String, dynamic>> get(
    String endpoint,
    String token,
  ) async {
    final uri = _requestUri(endpoint);
    late http.Response response;

    try {
      response = await http
          .get(
            uri,
            headers: {
              'Authorization': 'Bearer $token',
              'Content-Type': 'application/json',
              'Accept': 'application/json',
            },
          )
          .timeout(getTimeout);
    } on TimeoutException {
      throw Exception('The server request timed out. Please try again.');
    } on SocketException {
      throw Exception('Unable to connect to the server.');
    } on http.ClientException {
      throw Exception('Network error while connecting to the server.');
    } catch (e) {
      throw Exception('Unable to connect to server: $e');
    }

    return _handleResponse(response);
  }

  // Handle successful and unsuccessful backend responses.
  Map<String, dynamic> _handleResponse(
    http.Response response,
  ) {
    dynamic data;

    try {
      data = jsonDecode(response.body);
    } catch (e) {
      throw Exception('Invalid response received from server.');
    }

    if (response.statusCode >= 200 &&
        response.statusCode < 300) {
      if (data is Map) {
        return Map<String, dynamic>.from(data);
      }

      throw Exception(
        'Unexpected response received from server.',
      );
    }

    final message = data is Map
        ? data['detail']?.toString() ?? 'Request failed.'
        : 'Request failed.';

    throw Exception(message);
  }
}
