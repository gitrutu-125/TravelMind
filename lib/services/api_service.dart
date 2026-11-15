
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

class ApiService {
  // Keep your existing configured IP address.
  static const String baseUrl = 'http://192.168.1.36:8000';

  // AI generation and place discovery can take longer than normal requests.
  static const Duration postTimeout = Duration(minutes: 4);
  static const Duration getTimeout = Duration(seconds: 30);

  Future<Map<String, dynamic>> post(
    String endpoint,
    Map<String, dynamic> body,
  ) async {
    late http.Response response;

    try {
      response = await http
          .post(
            Uri.parse('$baseUrl$endpoint'),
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
        'Unable to connect to the server. '
        'Check that your phone and laptop are connected to the same Wi-Fi.',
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
    late http.Response response;

    try {
      response = await http
          .get(
            Uri.parse('$baseUrl$endpoint'),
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
