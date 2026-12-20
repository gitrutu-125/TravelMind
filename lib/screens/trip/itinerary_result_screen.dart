import 'package:flutter/material.dart';
import '../../main.dart' show authService, savedTripsRevision;

class ItineraryResultScreen extends StatelessWidget {
  final Map<String, dynamic> itinerary;

  const ItineraryResultScreen({super.key, required this.itinerary});

  static const Color primary = Color(0xFF5146C8);
  static const Color darkBlue = Color(0xFF17165C);
  static const Color background = Color(0xFFF8F8FF);

  // ---------------------------------------------------------
  // SAFE DATA HELPERS
  // ---------------------------------------------------------

  Map<String, dynamic> _toMap(dynamic value) {
    if (value is Map) {
      return Map<String, dynamic>.from(value);
    }
    return {};
  }

  List<dynamic> _toList(dynamic value) {
    return value is List ? value : [];
  }

  bool _isAvailable(dynamic value) {
    if (value == null) return false;

    final text = value.toString().trim().toLowerCase();

    return text.isNotEmpty &&
        text != 'null' &&
        text != 'none' &&
        text != 'n/a' &&
        text != 'na' &&
        text != 'not available' &&
        text != 'unavailable' &&
        text != 'unknown' &&
        text != '-';
  }

  String _text(dynamic value, [String fallback = '']) {
    if (!_isAvailable(value)) return fallback;
    return value.toString().trim();
  }

  String _firstAvailable(
    Map<String, dynamic> data,
    List<String> keys, {
    String fallback = '',
  }) {
    for (final key in keys) {
      if (_isAvailable(data[key])) {
        return data[key].toString().trim();
      }
    }
    return fallback;
  }

  String _formatDate(dynamic value) {
    if (!_isAvailable(value)) return '';

    final parsedDate = DateTime.tryParse(value.toString());

    if (parsedDate == null) return value.toString();

    return '${parsedDate.day.toString().padLeft(2, '0')}/'
        '${parsedDate.month.toString().padLeft(2, '0')}/'
        '${parsedDate.year}';
  }

  String _formatAmount(dynamic value) {
    if (!_isAvailable(value)) return '';

    final amount = double.tryParse(value.toString());

    if (amount == null) return value.toString();

    return '₹${amount.toStringAsFixed(0)}';
  }

  String _placeName(Map<String, dynamic> place) {
    return _firstAvailable(place, [
      'google_name',
      'name',
      'display_name',
      'title',
    ], fallback: 'Unnamed place');
  }

  String _placeCategory(Map<String, dynamic> place) {
    return _text(
      place['category'],
      'Place',
    ).replaceAll('_', ' ').toUpperCaseFirst();
  }

  // ---------------------------------------------------------
  // PRICE HANDLING - VERIFIED DATA ONLY
  // ---------------------------------------------------------

  String _readablePriceLevel(dynamic value) {
    if (!_isAvailable(value)) return '';

    final normalized = value.toString().trim().toUpperCase();

    const labels = {
      'PRICE_LEVEL_FREE': 'Free',
      'PRICE_LEVEL_INEXPENSIVE': 'Inexpensive',
      'PRICE_LEVEL_MODERATE': 'Moderate',
      'PRICE_LEVEL_EXPENSIVE': 'Expensive',
      'PRICE_LEVEL_VERY_EXPENSIVE': 'Very expensive',
      'FREE': 'Free',
      'INEXPENSIVE': 'Inexpensive',
      'MODERATE': 'Moderate',
      'EXPENSIVE': 'Expensive',
      'VERY_EXPENSIVE': 'Very expensive',
    };

    return labels[normalized] ?? value.toString().trim().replaceAll('_', ' ');
  }

  bool _hasVerifiedPrice(Map<String, dynamic> place) {
    return place['price_data_verified'] == true;
  }

  String _placePrice(Map<String, dynamic> place) {
    if (!_hasVerifiedPrice(place)) return '';

    final exactPrice =
        place['price'] ?? place['estimated_price'] ?? place['price_range'];

    if (_isAvailable(exactPrice)) {
      if (exactPrice is num) {
        return _formatAmount(exactPrice);
      }

      final parsed = double.tryParse(exactPrice.toString());

      if (parsed != null) {
        return _formatAmount(parsed);
      }

      return exactPrice.toString().trim();
    }

    final priceLabel = place['price_level_label'];

    if (_isAvailable(priceLabel)) {
      return _readablePriceLevel(priceLabel);
    }

    return _readablePriceLevel(place['price_level']);
  }

  bool _hasPrice(Map<String, dynamic> place) {
    return _hasVerifiedPrice(place) && _placePrice(place).isNotEmpty;
  }

  // ---------------------------------------------------------
  // RATING HANDLING - VERIFIED DATA ONLY
  // ---------------------------------------------------------

  bool _hasVerifiedRating(Map<String, dynamic> place) {
    return place['rating_data_verified'] == true ||
        place['google_data_verified'] == true;
  }

  String _placeRating(Map<String, dynamic> place) {
    if (!_hasVerifiedRating(place)) return '';

    final rating = place['rating'];

    if (!_isAvailable(rating)) return '';

    final ratingValue = double.tryParse(rating.toString());

    if (ratingValue == null || ratingValue < 0 || ratingValue > 5) {
      return '';
    }

    final reviews = place['review_count'] ?? place['user_rating_count'];

    if (_isAvailable(reviews)) {
      final reviewCount = int.tryParse(reviews.toString());

      if (reviewCount != null && reviewCount >= 0) {
        return '${ratingValue.toStringAsFixed(1)} ★ '
            '($reviewCount reviews)';
      }
    }

    return '${ratingValue.toStringAsFixed(1)} ★';
  }

  bool _hasRating(Map<String, dynamic> place) {
    if (!_hasVerifiedRating(place)) return false;

    final rating = place['rating'];

    if (!_isAvailable(rating)) return false;

    final value = double.tryParse(rating.toString());

    return value != null && value >= 0 && value <= 5;
  }

  // ---------------------------------------------------------
  // BUDGET MATCH
  // ---------------------------------------------------------

  String _budgetMatchLabel(dynamic value) {
    if (!_isAvailable(value)) return '';

    final normalized = value.toString().trim().toLowerCase();

    switch (normalized) {
      case 'budget_friendly':
      case 'within_budget':
      case 'good':
        return 'Budget friendly';

      case 'high_budget':
      case 'premium':
        return 'Premium option';

      case 'expensive':
        return 'Higher cost';

      case 'not_verified':
      case 'unknown':
        return '';

      default:
        return '';
    }
  }

  Color _budgetMatchColor(dynamic value) {
    final normalized = _text(value).toLowerCase();

    if (normalized == 'budget_friendly' ||
        normalized == 'within_budget' ||
        normalized == 'good') {
      return Colors.green;
    }

    if (normalized == 'high_budget' ||
        normalized == 'premium' ||
        normalized == 'expensive') {
      return Colors.deepOrange;
    }

    return Colors.blueGrey;
  }

  // ---------------------------------------------------------
  // DESTINATION-SPECIFIC DAILY PLACES
  // ---------------------------------------------------------

  List<Map<String, dynamic>> _mapsFromList(dynamic value) {
    return _toList(value)
        .whereType<Map>()
        .map((item) => _toMap(item))
        .where((place) => _placeName(place) != 'Unnamed place')
        .toList();
  }

  List<Map<String, dynamic>> _placesForDay({
    required List<Map<String, dynamic>> places,
    required int dayIndex,
    required int totalDays,
    int maximum = 2,
  }) {
    if (places.isEmpty || totalDays <= 0) return [];

    final start = (dayIndex * places.length) ~/ totalDays;
    final end = ((dayIndex + 1) * places.length) ~/ totalDays;

    if (start >= places.length || end <= start) return [];

    return places
        .sublist(start, end.clamp(0, places.length).toInt())
        .take(maximum)
        .toList();
  }

  List<Map<String, dynamic>> _buildDayPlaces({
    required Map<String, dynamic> categories,
    required int dayIndex,
    required int totalDays,
  }) {
    final attractions = _mapsFromList(categories['attractions']);
    final viewpoints = _mapsFromList(categories['viewpoints']);
    final sunsetSpots = _mapsFromList(categories['sunset_candidates']);
    final naturePlaces = _mapsFromList(categories['beaches_and_nature']);
    final foodPlaces = _mapsFromList(categories['food_places']);

    final result = <Map<String, dynamic>>[];

    result.addAll(
      _placesForDay(
        places: attractions,
        dayIndex: dayIndex,
        totalDays: totalDays,
        maximum: 2,
      ),
    );

    result.addAll(
      _placesForDay(
        places: viewpoints,
        dayIndex: dayIndex,
        totalDays: totalDays,
        maximum: 1,
      ),
    );

    result.addAll(
      _placesForDay(
        places: sunsetSpots,
        dayIndex: dayIndex,
        totalDays: totalDays,
        maximum: 1,
      ),
    );

    result.addAll(
      _placesForDay(
        places: naturePlaces,
        dayIndex: dayIndex,
        totalDays: totalDays,
        maximum: 1,
      ),
    );

    result.addAll(
      _placesForDay(
        places: foodPlaces,
        dayIndex: dayIndex,
        totalDays: totalDays,
        maximum: 2,
      ),
    );

    final seen = <String>{};

    return result.where((place) {
      final name = _placeName(place).toLowerCase();
      return seen.add(name);
    }).toList();
  }

  // ---------------------------------------------------------
  // BACKEND DAILY RECOMMENDATIONS
  // ---------------------------------------------------------

  List<Map<String, dynamic>> _buildDayPlacesFromRecommendations({
    required List<dynamic> dailyRecommendations,
    required int dayNumber,
  }) {
    final matchingDay = dailyRecommendations
        .map((item) => _toMap(item))
        .firstWhere(
          (item) =>
              int.tryParse(item['day_number']?.toString() ?? '') == dayNumber,
          orElse: () => <String, dynamic>{},
        );

    final recommendedPlaces = _toMap(matchingDay['recommended_places']);

    final places = <Map<String, dynamic>>[];

    const categories = [
      'attractions',
      'viewpoints',
      'beaches_and_nature',
      'food_places',
    ];

    for (final category in categories) {
      places.addAll(_mapsFromList(recommendedPlaces[category]));
    }

    final uniquePlaces = <Map<String, dynamic>>[];
    final seenNames = <String>{};

    for (final place in places) {
      final name = _placeName(place).trim().toLowerCase();

      if (name.isNotEmpty && seenNames.add(name)) {
        uniquePlaces.add(place);
      }
    }

    return uniquePlaces;
  }

  // ---------------------------------------------------------
  // MAIN BUILD
  // ---------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    final nestedItinerary = _toMap(itinerary['itinerary']);

    final generatedItinerary = nestedItinerary.isNotEmpty
        ? nestedItinerary
        : itinerary;

    final trip = _toMap(itinerary['trip']);
    final placeDiscovery = _toMap(itinerary['place_discovery']);
    final recommendations = _toMap(itinerary['recommendations']);

    final categories = _toMap(recommendations['categories']);

    final dailyRecommendations = _toList(
      recommendations['daily_recommendations'],
    );

    final dailyPlan = _toList(generatedItinerary['daily_plan']);

    final budgetPlan = _toMap(generatedItinerary['budget_plan']);

    // Budget service response is attached separately by the
    // trip planning screen as itinerary['budget_analysis'].
    final budgetAnalysis = _toMap(itinerary['budget_analysis']);

    final itineraryAllocation = _toMap(budgetPlan['allocation']);
    final budgetServiceAllocation = _toMap(budgetAnalysis['allocations']);

    final allocation = itineraryAllocation.isNotEmpty
        ? itineraryAllocation
        : budgetServiceAllocation;

    final totalBudget =
        budgetPlan['total_budget'] ??
        budgetAnalysis['total_budget'] ??
        trip['budget'];

    final startingLocation = _text(
      trip['starting_location'] ?? generatedItinerary['starting_location'],
      '-',
    );

    final destination = _text(
      trip['destination'] ?? generatedItinerary['destination'],
      '-',
    );

    final travelDate = trip['travel_date'] ?? generatedItinerary['travel_date'];

    final numberOfDays =
        trip['number_of_days'] ??
        generatedItinerary['number_of_days'] ??
        dailyPlan.length;

    final travellers =
        trip['travellers'] ?? generatedItinerary['travellers'] ?? 1;

    final travelStyle = _text(
      trip['travel_style'] ?? generatedItinerary['travel_style'],
      '-',
    );

    final generationMode = _text(itinerary['generation_mode'], 'AI itinerary');

    final placeStatus = _text(placeDiscovery['status'], 'unknown');

    final totalDays = dailyPlan.isNotEmpty
        ? dailyPlan.length
        : (int.tryParse(numberOfDays.toString()) ?? 1);

    return Scaffold(
      backgroundColor: background,
      appBar: AppBar(
        backgroundColor: primary,
        foregroundColor: Colors.white,
        elevation: 0,
        title: const Text('Your Trip Itinerary'),
        actions: [
          IconButton(
            tooltip: 'Save trip',
            icon: const Icon(Icons.bookmark_add_outlined),
            onPressed: () async {
              try {
                await authService.saveTrip(
                  destination: destination,
                  itinerary: itinerary,
                );
                savedTripsRevision.value++;
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('Trip saved')),
                  );
                }
              } catch (error) {
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text('Could not save trip: $error')),
                  );
                }
              }
            },
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // TRIP HEADER

            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  colors: [primary, darkBlue],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(
                    Icons.flight_takeoff,
                    color: Colors.white,
                    size: 32,
                  ),
                  const SizedBox(height: 14),
                  Text(
                    _text(
                      generatedItinerary['title'],
                      '$startingLocation to $destination',
                    ),
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 23,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 12),
                  _headerInfo(
                    Icons.location_on_outlined,
                    'From: $startingLocation',
                  ),
                  const SizedBox(height: 7),
                  _headerInfo(Icons.flag_outlined, 'To: $destination'),
                  if (_isAvailable(travelDate)) ...[
                    const SizedBox(height: 7),
                    _headerInfo(Icons.calendar_month, _formatDate(travelDate)),
                  ],
                  const SizedBox(height: 7),
                  _headerInfo(Icons.people_outline, '$travellers Traveller(s)'),
                  const SizedBox(height: 7),
                  _headerInfo(Icons.schedule, '$numberOfDays Days'),
                  const SizedBox(height: 7),
                  _headerInfo(
                    Icons.explore_outlined,
                    'Travel Style: $travelStyle',
                  ),
                  const SizedBox(height: 14),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 12,
                      vertical: 7,
                    ),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.15),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: Text(
                      'Generated using $generationMode',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 25),

            // DAY-WISE PLAN
            _sectionTitle('Your Day-wise Plan'),
            const SizedBox(height: 8),

            Text(
              'Your daily activities with places to explore '
              'around $destination.',
              style: TextStyle(color: Colors.grey.shade700, fontSize: 13),
            ),

            const SizedBox(height: 14),

            if (dailyPlan.isEmpty)
              _emptyMessage('No daily activities are available.')
            else
              ...dailyPlan.asMap().entries.map((entry) {
                final index = entry.key;
                final day = _toMap(entry.value);

                final dayNumber =
                    int.tryParse(day['day']?.toString() ?? '') ?? index + 1;

                final dayPlaces = dailyRecommendations.isNotEmpty
                    ? _buildDayPlacesFromRecommendations(
                        dailyRecommendations: dailyRecommendations,
                        dayNumber: dayNumber,
                      )
                    : _buildDayPlaces(
                        categories: categories,
                        dayIndex: index,
                        totalDays: totalDays,
                      );

                return _buildDayCard(day, dayPlaces);
              }),

            const SizedBox(height: 25),

            // BUDGET SECTION
            _sectionTitle('Estimated Budget Breakdown'),
            const SizedBox(height: 14),

            _buildBudgetCard(
              totalBudget: totalBudget,
              budgetPlan: budgetPlan,
              allocation: allocation,
              budgetAnalysis: budgetAnalysis,
            ),

            const SizedBox(height: 25),

            // RECOMMENDATIONS
            _sectionTitle('Recommended Places'),
            const SizedBox(height: 8),

            Text(
              'Explore places discovered around your destination.',
              style: TextStyle(color: Colors.grey.shade700, fontSize: 13),
            ),

            const SizedBox(height: 14),

            if (placeStatus != 'success')
              _placeUnavailableCard(
                _text(
                  placeDiscovery['message'],
                  'We could not find places right now. '
                  'Your daily itinerary is still available.',
                ),
              ),

            _buildPlaceSection(
              title: 'Tourist Attractions',
              icon: Icons.attractions_outlined,
              places: _toList(categories['attractions']),
            ),

            _buildPlaceSection(
              title: 'Viewpoints',
              icon: Icons.landscape_outlined,
              places: _toList(categories['viewpoints']),
            ),

            _buildPlaceSection(
              title: 'Sunset Spots',
              icon: Icons.wb_twilight,
              places: _toList(categories['sunset_candidates']),
            ),

            _buildPlaceSection(
              title: 'Beaches & Nature',
              icon: Icons.beach_access_outlined,
              places: _toList(categories['beaches_and_nature']),
            ),

            _buildPlaceSection(
              title: 'Restaurants & Food',
              icon: Icons.restaurant_outlined,
              places: _toList(categories['food_places']),
            ),

            _buildPlaceSection(
              title: 'Hotels & Accommodation',
              icon: Icons.hotel_outlined,
              places: _toList(categories['accommodation']),
            ),

            _buildPlaceSection(
              title: 'Other Places',
              icon: Icons.place_outlined,
              places: _toList(categories['other_places']),
            ),

            const SizedBox(height: 20),

            // USER-FRIENDLY TRAVEL TIP
            _buildTravelTip(),

            const SizedBox(height: 25),

            // BACK BUTTON
            SizedBox(
              width: double.infinity,
              height: 52,
              child: OutlinedButton.icon(
                onPressed: () {
                  Navigator.pop(context);
                },
                icon: const Icon(Icons.arrow_back),
                label: const Text('Back to Trip Planning'),
                style: OutlinedButton.styleFrom(
                  foregroundColor: primary,
                  side: const BorderSide(color: primary),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                  ),
                ),
              ),
            ),

            const SizedBox(height: 20),
          ],
        ),
      ),
    );
  }

  // ---------------------------------------------------------
  // SECTION TITLE
  // ---------------------------------------------------------

  Widget _sectionTitle(String title) {
    return Text(
      title,
      style: const TextStyle(
        color: darkBlue,
        fontSize: 20,
        fontWeight: FontWeight.bold,
      ),
    );
  }

  // ---------------------------------------------------------
  // HEADER INFORMATION
  // ---------------------------------------------------------

  Widget _headerInfo(IconData icon, String text) {
    return Row(
      children: [
        Icon(icon, color: Colors.white70, size: 18),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(color: Colors.white, fontSize: 13),
          ),
        ),
      ],
    );
  }

  // ---------------------------------------------------------
  // DAILY ITINERARY CARD
  // ---------------------------------------------------------

  Widget _buildDayCard(
    Map<String, dynamic> day,
    List<Map<String, dynamic>> dayPlaces,
  ) {
    final travelTip = _text(day['travel_tip']);

    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(17),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: primary.withValues(alpha: 0.13)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.04),
            blurRadius: 8,
            offset: const Offset(0, 3),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 13,
                  vertical: 9,
                ),
                decoration: BoxDecoration(
                  color: primary,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  'Day ${_text(day['day'], '-')}',
                  style: const TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  _text(day['theme'] ?? day['title'], 'Activities'),
                  style: const TextStyle(
                    color: darkBlue,
                    fontSize: 17,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ],
          ),

          const SizedBox(height: 9),

          if (_isAvailable(day['date']))
            Text(
              _formatDate(day['date']),
              style: const TextStyle(color: Colors.black54, fontSize: 13),
            ),

          const Divider(height: 25),

          _activityRow(Icons.wb_sunny_outlined, 'Morning', day['morning']),

          _activityRow(Icons.wb_twilight, 'Afternoon', day['afternoon']),

          _activityRow(Icons.nights_stay_outlined, 'Evening', day['evening']),

          // ACTUAL PLACES FOR THIS DAY
          if (dayPlaces.isNotEmpty) ...[
            const SizedBox(height: 5),
            const Divider(height: 25),

            const Row(
              children: [
                Icon(Icons.place_outlined, color: primary, size: 21),
                SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Places to explore today',
                    style: TextStyle(
                      color: darkBlue,
                      fontSize: 15,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),

            const SizedBox(height: 12),

            ...dayPlaces.map((place) {
              return _dayPlaceRow(place);
            }),
          ],

          if (travelTip.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: primary.withValues(alpha: 0.07),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.lightbulb_outline, color: primary, size: 19),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      travelTip,
                      style: const TextStyle(
                        fontSize: 12,
                        color: darkBlue,
                        height: 1.4,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // PLACE INSIDE DAILY PLAN
  // ---------------------------------------------------------

  Widget _dayPlaceRow(Map<String, dynamic> place) {
    final name = _placeName(place);
    final category = _placeCategory(place);

    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.location_on_outlined, color: primary, size: 18),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  style: const TextStyle(
                    color: darkBlue,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 3),
                Text(
                  category,
                  style: const TextStyle(color: Colors.black54, fontSize: 11),
                ),
                if (_isAvailable(place['google_address']) ||
                    _isAvailable(place['address'])) ...[
                  const SizedBox(height: 3),
                  Text(
                    _firstAvailable(place, ['google_address', 'address']),
                    style: const TextStyle(
                      color: Colors.black54,
                      fontSize: 11,
                      height: 1.4,
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // ACTIVITY ROW
  // ---------------------------------------------------------

  Widget _activityRow(IconData icon, String title, dynamic description) {
    final activity = _text(description);

    if (activity.isEmpty) {
      return const SizedBox.shrink();
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: 17),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: primary, size: 22),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontWeight: FontWeight.bold,
                    color: darkBlue,
                    fontSize: 14,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  activity,
                  style: const TextStyle(
                    color: Colors.black87,
                    fontSize: 13,
                    height: 1.45,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // BUDGET CARD
  // ---------------------------------------------------------

  Widget _buildBudgetCard({
    required dynamic totalBudget,
    required Map<String, dynamic> budgetPlan,
    required Map<String, dynamic> allocation,
    required Map<String, dynamic> budgetAnalysis,
  }) {
    final accommodation = allocation['accommodation'];
    final food = allocation['food'];
    final transport = allocation['transport'];

    // Support both backend allocation formats.
    final activities =
        allocation['activities_and_other'] ?? allocation['activities'];

    final perPersonPerDay = budgetAnalysis['per_person_per_day'];
    final budgetCategory = _text(budgetAnalysis['budget_category']);

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: primary.withValues(alpha: 0.15)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Total Trip Budget',
            style: TextStyle(color: Colors.black54, fontSize: 14),
          ),
          const SizedBox(height: 5),
          Text(
            _formatAmount(totalBudget).isEmpty
                ? 'Not specified'
                : _formatAmount(totalBudget),
            style: const TextStyle(
              color: primary,
              fontSize: 28,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 5),
          Text(
            _text(
              budgetPlan['budget_scope'],
              'Estimated budget',
            ).replaceAll('_', ' '),
            style: const TextStyle(color: Colors.black54, fontSize: 12),
          ),

          if (_isAvailable(perPersonPerDay) || budgetCategory.isNotEmpty) ...[
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(11),
              decoration: BoxDecoration(
                color: primary.withValues(alpha: 0.06),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (_isAvailable(perPersonPerDay))
                    Text(
                      'Per person per day: '
                      '${_formatAmount(perPersonPerDay)}',
                      style: const TextStyle(
                        color: darkBlue,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  if (budgetCategory.isNotEmpty) ...[
                    if (_isAvailable(perPersonPerDay))
                      const SizedBox(height: 5),
                    Text(
                      'Budget category: '
                      '${budgetCategory.replaceAll('_', ' ')}',
                      style: const TextStyle(
                        color: darkBlue,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ],

          const Divider(height: 28),

          if (_isAvailable(accommodation))
            _budgetRow('Accommodation', accommodation, Icons.hotel_outlined),

          if (_isAvailable(food))
            _budgetRow('Food', food, Icons.restaurant_outlined),

          if (_isAvailable(transport))
            _budgetRow('Transport', transport, Icons.directions_bus_outlined),

          if (_isAvailable(activities))
            _budgetRow(
              'Activities & Other',
              activities,
              Icons.local_activity_outlined,
            ),
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // BUDGET ROW
  // ---------------------------------------------------------

  Widget _budgetRow(String title, dynamic amount, IconData icon) {
    final formattedAmount = _formatAmount(amount);

    if (formattedAmount.isEmpty) {
      return const SizedBox.shrink();
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: 17),
      child: Row(
        children: [
          Icon(icon, color: primary, size: 22),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              title,
              style: const TextStyle(fontSize: 14, color: Colors.black87),
            ),
          ),
          Text(
            formattedAmount,
            style: const TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.bold,
              color: darkBlue,
            ),
          ),
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // RECOMMENDATION CATEGORY
  // ---------------------------------------------------------

  Widget _buildPlaceSection({
    required String title,
    required IconData icon,
    required List<dynamic> places,
  }) {
    final validPlaces = places
        .whereType<Map>()
        .map((item) => _toMap(item))
        .where((place) => _placeName(place) != 'Unnamed place')
        .toList();

    if (validPlaces.isEmpty) {
      return const SizedBox.shrink();
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 16),
        Row(
          children: [
            Icon(icon, color: primary, size: 23),
            const SizedBox(width: 9),
            Expanded(
              child: Text(
                title,
                style: const TextStyle(
                  color: darkBlue,
                  fontSize: 17,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
            Text(
              '${validPlaces.length}',
              style: const TextStyle(
                color: primary,
                fontWeight: FontWeight.bold,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        ...validPlaces.map((place) {
          return _buildPlaceCard(place);
        }),
      ],
    );
  }

  // ---------------------------------------------------------
  // INDIVIDUAL PLACE CARD
  // ---------------------------------------------------------

  Widget _buildPlaceCard(Map<String, dynamic> place) {
    final address = _firstAvailable(place, ['google_address', 'address']);

    final reason = _firstAvailable(place, ['recommendation_reason']);

    final latitude = place['latitude'];
    final longitude = place['longitude'];

    final hasCoordinates = _isAvailable(latitude) && _isAvailable(longitude);

    final ratingAvailable = _hasRating(place);
    final priceAvailable = _hasPrice(place);

    final budgetLabel = _budgetMatchLabel(place['budget_match']);

    final ratingText = _placeRating(place);
    final priceText = _placePrice(place);

    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: primary.withValues(alpha: 0.13)),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.03),
            blurRadius: 6,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            _placeName(place),
            style: const TextStyle(
              color: darkBlue,
              fontSize: 16,
              fontWeight: FontWeight.bold,
            ),
          ),

          const SizedBox(height: 7),

          Container(
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
            decoration: BoxDecoration(
              color: primary.withValues(alpha: 0.09),
              borderRadius: BorderRadius.circular(20),
            ),
            child: Text(
              _placeCategory(place),
              style: const TextStyle(
                color: primary,
                fontSize: 11,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),

          if (ratingAvailable) ...[
            const SizedBox(height: 12),
            _placeInfoRow(
              icon: Icons.star,
              iconColor: Colors.orange,
              value: ratingText,
            ),
          ],

          if (priceAvailable && priceText.isNotEmpty) ...[
            const SizedBox(height: 8),
            _placeInfoRow(
              icon: Icons.currency_rupee,
              iconColor: primary,
              value: priceText,
            ),
          ],

          if (budgetLabel.isNotEmpty) ...[
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: _budgetMatchColor(place['budget_match'])
                    .withValues(alpha: 0.10),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Text(
                budgetLabel,
                style: TextStyle(
                  color: _budgetMatchColor(place['budget_match']),
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],

          if (address.isNotEmpty) ...[
            const SizedBox(height: 12),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(
                  Icons.location_on_outlined,
                  color: primary,
                  size: 18,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    address,
                    style: const TextStyle(
                      fontSize: 12,
                      color: Colors.black87,
                      height: 1.5,
                    ),
                  ),
                ),
              ],
            ),
          ],

          if (hasCoordinates) ...[
            const SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.map_outlined, color: primary, size: 16),
                const SizedBox(width: 7),
                Expanded(
                  child: Text(
                    'Coordinates: $latitude, $longitude',
                    style: const TextStyle(fontSize: 11, color: Colors.black54),
                  ),
                ),
              ],
            ),
          ],

          if (reason.isNotEmpty) ...[
            const SizedBox(height: 12),
            Text(
              reason,
              style: const TextStyle(
                fontSize: 12,
                color: darkBlue,
                height: 1.5,
              ),
            ),
          ],
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // PLACE INFORMATION ROW
  // ---------------------------------------------------------

  Widget _placeInfoRow({
    required IconData icon,
    required Color iconColor,
    required String value,
  }) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Icon(icon, color: iconColor, size: 19),
        const SizedBox(width: 7),
        Expanded(
          child: Text(
            value,
            style: const TextStyle(
              fontSize: 13,
              color: Colors.black87,
              fontWeight: FontWeight.w500,
            ),
          ),
        ),
      ],
    );
  }

  // ---------------------------------------------------------
  // USER-FRIENDLY TRAVEL TIP
  // ---------------------------------------------------------

  Widget _buildTravelTip() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: const Color(0xFFEFF4FF),
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: primary.withValues(alpha: 0.18)),
      ),
      child: const Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.tips_and_updates_outlined, color: primary, size: 23),
          SizedBox(width: 11),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Before you travel',
                  style: TextStyle(
                    color: darkBlue,
                    fontSize: 14,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                SizedBox(height: 5),
                Text(
                  'Your itinerary and budget are estimates. '
                  'Please check local prices, opening hours '
                  'and travel conditions before visiting.',
                  style: TextStyle(
                    color: Colors.black87,
                    fontSize: 12,
                    height: 1.5,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ---------------------------------------------------------
  // EMPTY MESSAGE
  // ---------------------------------------------------------

  Widget _emptyMessage(String message) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
      ),
      child: Text(
        message,
        style: const TextStyle(color: Colors.black54, fontSize: 13),
      ),
    );
  }

  // ---------------------------------------------------------
  // PLACE DISCOVERY UNAVAILABLE
  // ---------------------------------------------------------

  Widget _placeUnavailableCard(String message) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(15),
      decoration: BoxDecoration(
        color: Colors.orange.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.orange.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.info_outline, color: Colors.deepOrange),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              message,
              style: const TextStyle(
                color: Colors.black87,
                fontSize: 13,
                height: 1.5,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------
// STRING EXTENSION
// ---------------------------------------------------------

extension StringCapitalization on String {
  String toUpperCaseFirst() {
    if (isEmpty) return this;

    return '${this[0].toUpperCase()}${substring(1)}';
  }
}
