import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:geolocator/geolocator.dart';
import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

class TrafficMapScreen extends StatefulWidget {
  const TrafficMapScreen({super.key});

  @override
  State<TrafficMapScreen> createState() => _TrafficMapScreenState();
}

class _TrafficMapScreenState extends State<TrafficMapScreen> {
  static const Color primary = Color(0xFF5146C8);
  static const LatLng _indiaCenter = LatLng(22.9734, 78.6569);
  static const Duration _searchInterval = Duration(seconds: 1);

  final MapController _mapController = MapController();
  final TextEditingController _searchController = TextEditingController();

  LatLng? _currentLocation;
  _Destination? _destination;
  DateTime? _lastNominatimRequest;
  final Map<String, List<_Destination>> _searchCache = {};
  bool _loadingLocation = false;
  bool _searching = false;
  String? _locationMessage;
  String? _searchMessage;

  @override
  void initState() {
    super.initState();
    // Location is optional. The map is available immediately while this runs.
    unawaited(_locateUser(moveCamera: false, showErrors: false));
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _locateUser({
    required bool moveCamera,
    bool showErrors = true,
  }) async {
    if (_loadingLocation) return;
    setState(() {
      _loadingLocation = true;
      _locationMessage = null;
    });

    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) {
        throw const _LocationException(
          'Location services are off. Enable GPS to find your location.',
        );
      }

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied) {
        throw const _LocationException(
          'Location permission was denied. You can still search and use the map.',
        );
      }
      if (permission == LocationPermission.deniedForever) {
        throw const _LocationException(
          'Location permission is permanently denied. Enable it in app settings.',
          canOpenSettings: true,
        );
      }

      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 20),
        ),
      );
      final point = LatLng(position.latitude, position.longitude);
      if (!mounted) return;
      setState(() {
        _currentLocation = point;
        _locationMessage = null;
      });
      if (moveCamera) _mapController.move(point, 15);
    } on _LocationException catch (error) {
      if (mounted && showErrors) {
        setState(() => _locationMessage = error.message);
        if (error.canOpenSettings) _showLocationSettingsAction();
      }
    } on TimeoutException {
      if (mounted && showErrors) {
        setState(() => _locationMessage = 'Location request timed out. Please try again.');
      }
    } catch (_) {
      if (mounted && showErrors) {
        setState(() => _locationMessage = 'Could not retrieve your location. Please try again.');
      }
    } finally {
      if (mounted) setState(() => _loadingLocation = false);
    }
  }

  void _showLocationSettingsAction() {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: const Text('Allow location access in your device settings.'),
        action: SnackBarAction(
          label: 'Settings',
          onPressed: Geolocator.openAppSettings,
        ),
      ),
    );
  }

  Future<void> _searchDestination() async {
    final query = _searchController.text.trim();
    if (query.isEmpty) {
      setState(() => _searchMessage = 'Enter an Indian city or destination to search.');
      return;
    }
    if (_searching) return;

    setState(() {
      _searching = true;
      _searchMessage = null;
    });
    try {
      final cacheKey = query.toLowerCase();
      final cached = _searchCache[cacheKey];
      final matches = cached ?? await _searchWithFallback(query);
      _searchCache[cacheKey] = matches;
      if (!mounted) return;
      if (matches.isEmpty) {
        setState(() => _searchMessage = 'Destination not found in India. Check the name and try again.');
      } else if (matches.length == 1) {
        _selectDestination(matches.single);
      } else {
        final selected = await showModalBottomSheet<_Destination>(
          context: context,
          showDragHandle: true,
          backgroundColor: Theme.of(context).scaffoldBackgroundColor,
          builder: (context) => SafeArea(
            child: ListView(
              shrinkWrap: true,
              children: [
                Padding(
                  padding: EdgeInsets.fromLTRB(20, 4, 20, 10),
                  child: Text('Select a destination', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
                ),
                for (final match in matches)
                  ListTile(
                    leading: const Icon(Icons.place, color: Colors.red),
                    title: Text(match.name, maxLines: 2, overflow: TextOverflow.ellipsis),
                    subtitle: Text('${match.point.latitude.toStringAsFixed(5)}, ${match.point.longitude.toStringAsFixed(5)}'),
                    onTap: () => Navigator.pop(context, match),
                  ),
              ],
            ),
          ),
        );
        if (selected != null) _selectDestination(selected);
      }
    } on SocketException {
      if (mounted) setState(() => _searchMessage = 'No internet connection. Check your network and retry.');
    } on http.ClientException {
      if (mounted) setState(() => _searchMessage = 'No internet connection. Check your network and retry.');
    } on _SearchTimeoutException {
      if (mounted) setState(() => _searchMessage = 'Destination search timed out. Please retry in a moment.');
    } on TimeoutException {
      if (mounted) setState(() => _searchMessage = 'Destination search timed out. Please retry in a moment.');
    } on _SearchServiceException catch (error) {
      if (mounted) setState(() => _searchMessage = error.message);
    } on FormatException {
      if (mounted) setState(() => _searchMessage = 'The search service returned an invalid response. Please retry.');
    } catch (_) {
      if (mounted) setState(() => _searchMessage = 'Could not search destinations. Please retry.');
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  Future<void> _waitForNominatimSlot() async {
    final lastRequest = _lastNominatimRequest;
    if (lastRequest != null) {
      final elapsed = DateTime.now().difference(lastRequest);
      if (elapsed < _searchInterval) {
        await Future<void>.delayed(_searchInterval - elapsed);
      }
    }
    _lastNominatimRequest = DateTime.now();
  }

  Future<List<_Destination>> _searchWithFallback(String query) async {
    try {
      return await _searchNominatim(query);
    } on _SearchTimeoutException {
      return _searchPhoton(query);
    } on _SearchServiceException catch (error) {
      // Do not retry or bypass an explicit Nominatim rate-limit response.
      if (error.rateLimited) rethrow;
      return _searchPhoton(query);
    }
  }

  Future<List<_Destination>> _searchNominatim(String query) async {
    final uri = Uri.https('nominatim.openstreetmap.org', '/search', {
      'q': query,
      'format': 'jsonv2',
      'countrycodes': 'in',
      'limit': '5',
      'addressdetails': '1',
    });

    for (var attempt = 0; attempt < 2; attempt++) {
      await _waitForNominatimSlot();
      http.Response response;
      try {
        response = await http.get(uri, headers: const {
          'Accept': 'application/json',
          'User-Agent': 'TravelMind/1.0 (Flutter destination search)',
        }).timeout(const Duration(seconds: 25));
      } on TimeoutException {
        if (attempt == 0) {
          await Future<void>.delayed(const Duration(milliseconds: 1200));
          continue;
        }
        throw const _SearchTimeoutException();
      }

      if (response.statusCode == 429) {
        throw const _SearchServiceException(
          'Search is temporarily rate-limited. Please wait before trying again.',
          rateLimited: true,
        );
      }
      if (response.statusCode >= 500 && attempt == 0) {
        await Future<void>.delayed(const Duration(milliseconds: 1200));
        continue;
      }
      if (response.statusCode != 200) {
        throw _SearchServiceException(
          response.statusCode >= 500
              ? 'Search service unavailable. Please try again shortly.'
              : 'Destination search was rejected by the search service.',
        );
      }

      final decoded = jsonDecode(response.body);
      if (decoded is! List) throw const FormatException('Expected a list of destinations.');
      return decoded.whereType<Map<String, dynamic>>().map((item) {
        final latitude = double.tryParse('${item['lat']}');
        final longitude = double.tryParse('${item['lon']}');
        if (!_isValidCoordinate(latitude, longitude)) return null;
        return _Destination(
          name: '${item['display_name'] ?? query}',
          point: LatLng(latitude!, longitude!),
        );
      }).whereType<_Destination>().toList();
    }
    throw const _SearchTimeoutException();
  }

  Future<List<_Destination>> _searchPhoton(String query) async {
    final uri = Uri.https('photon.komoot.io', '/api/', {
      'q': query,
      'limit': '5',
      'lang': 'en',
    });
    final response = await http.get(uri, headers: const {
      'Accept': 'application/geo+json, application/json',
      'User-Agent': 'TravelMind/1.0 (Flutter destination search)',
    }).timeout(const Duration(seconds: 20));

    if (response.statusCode != 200) {
      throw const _SearchServiceException(
        'Search service unavailable. Please try again shortly.',
      );
    }
    final decoded = jsonDecode(response.body);
    if (decoded is! Map<String, dynamic> || decoded['features'] is! List) {
      throw const FormatException('Expected Photon GeoJSON features.');
    }
    final features = decoded['features'] as List;
    return features.whereType<Map<String, dynamic>>().map((feature) {
      final properties = feature['properties'];
      final coordinates = (feature['geometry'] as Map?)?['coordinates'];
      if (properties is! Map || coordinates is! List || coordinates.length < 2) {
        return null;
      }
      // Photon has no India-only query parameter. Keep only results explicitly
      // identified as India so the fallback cannot select a similarly named
      // place in another country.
      if ('${properties['country']}'.toLowerCase() != 'india') return null;
      final longitude = double.tryParse('${coordinates[0]}');
      final latitude = double.tryParse('${coordinates[1]}');
      if (!_isValidCoordinate(latitude, longitude)) return null;
      final name = properties['name'] ?? properties['city'] ?? query;
      final parts = <String>[
        '$name',
        if (properties['state'] != null) '${properties['state']}',
        'India',
      ];
      return _Destination(
        name: parts.join(', '),
        point: LatLng(latitude!, longitude!),
      );
    }).whereType<_Destination>().toList();
  }

  bool _isValidCoordinate(double? latitude, double? longitude) =>
      latitude != null &&
      longitude != null &&
      latitude >= -90 &&
      latitude <= 90 &&
      longitude >= -180 &&
      longitude <= 180;

  void _selectDestination(_Destination destination) {
    setState(() {
      _destination = destination;
      _searchMessage = null;
    });
    _mapController.move(destination.point, 14);
  }

  void _showMarkerDetails({required String title, required String detail}) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: TextStyle(color: Theme.of(context).colorScheme.onSurface, fontSize: 18, fontWeight: FontWeight.bold)),
              const SizedBox(height: 8),
              Text(detail, style: TextStyle(color: Theme.of(context).colorScheme.onSurface)),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final markers = <Marker>[
      if (_currentLocation case final point?)
        Marker(
          point: point,
          width: 48,
          height: 48,
          child: IconButton(
            tooltip: 'Current location',
            onPressed: () => _showMarkerDetails(
              title: 'Current location',
              detail: '${point.latitude.toStringAsFixed(6)}, ${point.longitude.toStringAsFixed(6)}',
            ),
            icon: const Icon(Icons.my_location, color: Colors.blue, size: 38),
          ),
        ),
      if (_destination case final destination?)
        Marker(
          point: destination.point,
          width: 48,
          height: 48,
          child: IconButton(
            tooltip: 'Selected destination',
            onPressed: () => _showMarkerDetails(
              title: destination.name,
              detail: 'Coordinates: ${destination.point.latitude.toStringAsFixed(6)}, ${destination.point.longitude.toStringAsFixed(6)}',
            ),
            icon: const Icon(Icons.location_pin, color: Colors.red, size: 44),
          ),
        ),
    ];

    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(
        title: Text('Explore Map', style: TextStyle(color: Theme.of(context).colorScheme.onSurface, fontWeight: FontWeight.bold)),
        backgroundColor: Theme.of(context).colorScheme.surface,
        foregroundColor: Theme.of(context).colorScheme.onSurface,
        elevation: 0,
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
            child: Column(
              children: [
                TextField(
                  controller: _searchController,
                  textInputAction: TextInputAction.search,
                  onSubmitted: (_) => _searchDestination(),
                  decoration: InputDecoration(
                    hintText: 'Search Indian destinations',
                    prefixIcon: const Icon(Icons.search, color: primary),
                    suffixIcon: _searching
                        ? const Padding(padding: EdgeInsets.all(14), child: SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)))
                        : IconButton(icon: const Icon(Icons.arrow_forward, color: primary), tooltip: 'Search', onPressed: _searchDestination),
                    filled: true,
                    fillColor: Theme.of(context).colorScheme.surface,
                    border: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: BorderSide.none),
                  ),
                ),
                if (_searchMessage != null)
                  Align(alignment: Alignment.centerLeft, child: Padding(padding: const EdgeInsets.only(top: 6, left: 4), child: Text(_searchMessage!, style: const TextStyle(color: Colors.red, fontSize: 12)))),
                if (_destination != null)
                  Container(
                    width: double.infinity,
                    margin: const EdgeInsets.only(top: 8),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(color: Theme.of(context).colorScheme.surface, borderRadius: BorderRadius.circular(12)),
                    child: Text('${_destination!.name}\n${_destination!.point.latitude.toStringAsFixed(6)}, ${_destination!.point.longitude.toStringAsFixed(6)}', maxLines: 2, overflow: TextOverflow.ellipsis, style: TextStyle(color: Theme.of(context).colorScheme.onSurface, fontSize: 12)),
                  ),
              ],
            ),
          ),
          Expanded(
            child: Stack(
              children: [
                FlutterMap(
                  mapController: _mapController,
                  options: const MapOptions(initialCenter: _indiaCenter, initialZoom: 4.8, minZoom: 3, maxZoom: 19),
                  children: [
                    TileLayer(
                      urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                      userAgentPackageName: 'com.example.trip_planner',
                    ),
                    MarkerLayer(markers: markers),
                    const RichAttributionWidget(
                      alignment: AttributionAlignment.bottomRight,
                      attributions: [TextSourceAttribution('© OpenStreetMap contributors')],
                    ),
                  ],
                ),
                Positioned(
                  right: 14,
                  bottom: 48,
                  child: Column(
                    children: [
                      _mapButton(icon: Icons.add, tooltip: 'Zoom in', onPressed: () => _mapController.move(_mapController.camera.center, (_mapController.camera.zoom + 1).clamp(3, 19).toDouble())),
                      const SizedBox(height: 8),
                      _mapButton(icon: Icons.remove, tooltip: 'Zoom out', onPressed: () => _mapController.move(_mapController.camera.center, (_mapController.camera.zoom - 1).clamp(3, 19).toDouble())),
                      const SizedBox(height: 8),
                      _mapButton(
                        icon: _loadingLocation ? null : Icons.my_location,
                        tooltip: 'Go to current location',
                        onPressed: _loadingLocation ? null : () => _locateUser(moveCamera: true),
                        child: _loadingLocation ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: primary)) : null,
                      ),
                    ],
                  ),
                ),
                if (_locationMessage != null)
                  Positioned(
                    left: 12,
                    right: 76,
                    top: 12,
                    child: Material(
                      elevation: 2,
                      color: Theme.of(context).colorScheme.surface,
                      borderRadius: BorderRadius.circular(12),
                      child: Padding(padding: const EdgeInsets.all(10), child: Text(_locationMessage!, style: TextStyle(color: Theme.of(context).colorScheme.onSurface, fontSize: 12))),
                    ),
                  ),
              ],
            ),
          ),
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.my_location, color: Colors.blue, size: 18),
                SizedBox(width: 5),
                Text('Current location', style: TextStyle(fontSize: 12)),
                SizedBox(width: 18),
                Icon(Icons.location_pin, color: Colors.red, size: 20),
                SizedBox(width: 3),
                Text('Selected destination', style: TextStyle(fontSize: 12)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _mapButton({required IconData? icon, required String tooltip, required VoidCallback? onPressed, Widget? child}) {
    return Material(
      color: Theme.of(context).colorScheme.surface,
      elevation: 3,
      borderRadius: BorderRadius.circular(12),
      child: SizedBox(
        width: 46,
        height: 46,
        child: IconButton(tooltip: tooltip, onPressed: onPressed, icon: child ?? Icon(icon, color: primary)),
      ),
    );
  }
}

class _Destination {
  const _Destination({required this.name, required this.point});
  final String name;
  final LatLng point;
}

class _LocationException implements Exception {
  const _LocationException(this.message, {this.canOpenSettings = false});
  final String message;
  final bool canOpenSettings;
}

class _SearchTimeoutException implements Exception {
  const _SearchTimeoutException();
}

class _SearchServiceException implements Exception {
  const _SearchServiceException(this.message, {this.rateLimited = false});

  final String message;
  final bool rateLimited;
}
