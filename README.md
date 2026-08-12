# Foster City Kids Park Finder

Interactive dashboard ranking parks/playgrounds within 10 miles of Foster City for kid-friendly outings.

Data sources:
- OpenStreetMap / Overpass for base park/playground inventory and amenity tags
- Google Maps links for navigation/manual verification
- Official city/county parks pages linked as verification sources by area

Caveat: OSM amenity tags are incomplete. Verify bathrooms, shade, fencing, current hours, and equipment condition before a long drive.


## Scoring methodology

Each listing starts at zero and earns/loses points from observable public-data signals:

- Play value: +32 playground mapped, +18 playground in name, +16 park/open space, +5 nature/trail outing, +4 waterfront/scenic interest.
- Parent practicality: +10 restrooms, +7 fenced, +6 picnic tables, +5 drinking water, +5 shade, +4 parking, +4 accessibility, +3 benches/surface, +2 sports features.
- Distance: +18 within 3 miles, +13 within 7 miles, +8 within 10 miles.
- Penalties: -24 likely school/childcare property, -35 restricted/private access, -7 nature reserve without confirmed playground.
- Confidence rises when OSM has amenity/operator/address tags.

Caveat: OSM amenity tags are incomplete. Verify bathrooms, shade, fencing, current hours, and equipment condition before a longer drive.
