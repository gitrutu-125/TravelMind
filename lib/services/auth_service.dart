
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'api_service.dart';

class AuthService {
  final ApiService _api = ApiService();

  final FlutterSecureStorage _storage =
      const FlutterSecureStorage();

  Future<Map<String, dynamic>> register({
    required String name,
    required String email,
    required String password,
  }) async {
    return await _api.post(
      '/api/auth/register',
      {
        'name': name,
        'email': email,
        'password': password,
      },
    );
  }

  Future<Map<String, dynamic>> login({
    required String email,
    required String password,
  }) async {
    final result = await _api.post(
      '/api/auth/login',
      {
        'email': email,
        'password': password,
      },
    );

    await _saveToken(result['access_token']);
    return await getCurrentUser();
  }

  Future<Map<String, dynamic>> googleLogin(
    String idToken,
  ) async {
    final result = await _api.post(
      '/api/auth/google',
      {
        'id_token': idToken,
      },
    );

    await _saveToken(result['access_token']);
    return await getCurrentUser();
  }

  Future<void> _saveToken(String token) async {
    await _storage.write(
      key: 'access_token',
      value: token,
    );
  }

  Future<String?> getToken() async {
    return await _storage.read(key: 'access_token');
  }

  Future<Map<String, dynamic>> getCurrentUser() async {
    final token = await getToken();

    if (token == null) {
      throw Exception('Please log in again');
    }

    return await _api.get('/api/auth/me', token);
  }

  Future<Map<String, dynamic>> updateProfile({required String name}) async {
    final token = await getToken();
    if (token == null || token.isEmpty) {
      throw Exception('Please log in again');
    }
    return await _api.patch('/api/auth/me', {'name': name.trim()}, token);
  }

  Future<Map<String, dynamic>> updateSettings(
    Map<String, dynamic> settings,
  ) async {
    final token = await getToken();
    if (token == null || token.isEmpty) throw Exception('Please log in again');
    return _api.put('/api/auth/settings', settings, token);
  }

  Future<Map<String, dynamic>> getSettings() async {
    final token = await getToken();
    if (token == null || token.isEmpty) throw Exception('Please log in again');
    return _api.get('/api/auth/settings', token);
  }

  Future<List<Map<String, dynamic>>> getSavedTrips() async {
    final token = await getToken();
    if (token == null || token.isEmpty) throw Exception('Please log in again');
    final result = await _api.get('/trips/saved', token);
    final trips = result['trips'];
    if (trips is List) {
      return trips.whereType<Map>()
          .map((trip) => Map<String, dynamic>.from(trip)).toList();
    }
    return [];
  }

  Future<Map<String, dynamic>> saveTrip({
    required String destination,
    required Map<String, dynamic> itinerary,
  }) async {
    final token = await getToken();
    if (token == null || token.isEmpty) throw Exception('Please log in again');
    return _api.post('/trips/saved', {
      'destination': destination,
      'itinerary': itinerary,
    }, token: token);
  }

  Future<void> deleteSavedTrip(int id) async {
    final token = await getToken();
    if (token == null || token.isEmpty) throw Exception('Please log in again');
    await _api.delete('/trips/saved/$id', token);
  }

  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    final token = await getToken();
    if (token == null || token.isEmpty) throw Exception('Please log in again');
    await _api.put('/api/auth/change-password', {
      'current_password': currentPassword,
      'new_password': newPassword,
    }, token);
  }

  Future<void> logout() async {
    await _storage.delete(key: 'access_token');
  }

  Future<Map<String, dynamic>?> restoreSession() async {
    final token = await getToken();
    if (token == null || token.isEmpty) return null;
    try {
      return await _api.get('/api/auth/me', token);
    } on ApiException catch (error) {
      if (error.statusCode == 401 || error.statusCode == 403) {
        await logout();
        return null;
      }
      rethrow;
    }
  }
}
