"""Structured middle-school interactive geography micro-lessons for /learn."""

LEARN_TOPICS = [
    {
        'slug': 'latitude-seasons',
        'icon': 'compass',
        'lab_type': 'seasons_slider',
        'title': 'Latitude, Longitude & Seasons',
        'summary': 'How invisible grid lines and Earth’s 23.44° axial tilt explain sunlight, coordinates, and opposite seasons.',
        'minutes': 3,
        'example_countries': ['Ecuador', 'Norway', 'Australia', 'Japan'],
        'sections': [
            {
                'heading': 'Two Sets of Reference Lines',
                'body': (
                    'Latitude parallels run east–west and measure angular distance north or south of the Equator (0°). '
                    'Longitude meridians run north–south from pole to pole and measure distance east or west of the '
                    'Prime Meridian (0° in Greenwich, London).'
                ),
            },
            {
                'heading': 'Why Seasons Are Opposite',
                'body': (
                    'Earth rotates on a 23.44° tilted axis. In June, the Northern Hemisphere tilts toward the Sun '
                    '(summer in Japan and Norway) while the Southern Hemisphere tilts away (winter in Australia). '
                    'In December, the subsolar point shifts south to the Tropic of Capricorn (23.44° S) and seasons flip.'
                ),
            },
            {
                'heading': 'Key Circles to Memorize',
                'body': 'Equator (0°), Tropics of Cancer & Capricorn (23.44° N/S), Arctic & Antarctic Circles (66.56° N/S).',
            },
        ],
        'mini_quiz': [
            {
                'question': 'Which line divides Earth into the Northern and Southern Hemispheres?',
                'options': ['The Equator (0°)', 'The Prime Meridian (0°)', 'The International Date Line', 'The Arctic Circle'],
                'correct': 'The Equator (0°)',
                'explanation': 'The Equator sits at 0° latitude and divides Earth evenly into north and south hemispheres.',
            },
            {
                'question': 'When it is summer in Norway (Northern Hemisphere), what season is it in Australia?',
                'options': ['Winter', 'Summer', 'Spring', 'There are no seasons'],
                'correct': 'Winter',
                'explanation': 'Because of Earth’s 23.44° axial tilt, the Southern Hemisphere receives opposite seasons.',
            },
            {
                'question': 'Which coordinates measure angular distance east or west of Greenwich?',
                'options': ['Longitude', 'Latitude', 'Elevation', 'Declination'],
                'correct': 'Longitude',
                'explanation': 'Longitude meridians converge at the poles and measure east–west degrees from the Prime Meridian.',
            },
        ],
    },
    {
        'slug': 'borders-landlocked',
        'icon': 'map',
        'lab_type': 'coastline_explorer',
        'title': 'Coastlines, Islands, Straits & Landlocked Nations',
        'summary': 'How lagoons, islands, archipelagos, straits, and landlocked borders shape trade and travel.',
        'minutes': 3,
        'example_countries': ['Switzerland', 'Bolivia', 'Japan', 'Brazil'],
        'sections': [
            {
                'heading': 'Coastlines vs. Landlocked Access',
                'body': (
                    'A landlocked country has no direct ocean coastline. Nations like Switzerland and Bolivia rely on '
                    'rivers, railways, pipelines, and neighboring ports for maritime trade.'
                ),
            },
            {
                'heading': 'Islands, Archipelagos & Lagoons',
                'body': (
                    'An island is surrounded on all sides by water. Chains of islands—like Japan or Indonesia—form '
                    'archipelagos. Sheltered coastal water behind barrier islands or coral reefs forms a lagoon or atoll.'
                ),
            },
            {
                'heading': 'Straits & Isthmuses',
                'body': (
                    'A strait is a narrow sea passage connecting two larger bodies of water (Gibraltar, Malacca). '
                    'An isthmus is a narrow land bridge connecting two continents (Panama).'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'What distinguishes a strait from an isthmus?',
                'options': [
                    'A strait connects two bodies of water; an isthmus connects two landmasses',
                    'A strait is only in deserts; an isthmus is frozen',
                    'An isthmus is deeper than an ocean trench',
                    'They are identical terms',
                ],
                'correct': 'A strait connects two bodies of water; an isthmus connects two landmasses',
                'explanation': 'Think of Gibraltar (water corridor) vs. Panama (narrow land bridge).',
            },
            {
                'question': 'What is a group or chain of islands called?',
                'options': ['Archipelago', 'Peninsula', 'Plateau', 'Delta'],
                'correct': 'Archipelago',
                'explanation': 'Japan, the Philippines, and Indonesia are major volcanic archipelagos.',
            },
            {
                'question': 'Which country sits between France and Portugal overland?',
                'options': ['Spain', 'Italy', 'Germany', 'Poland'],
                'correct': 'Spain',
                'explanation': 'France and Portugal share land borders with Spain on the Iberian Peninsula.',
            },
        ],
    },
    {
        'slug': 'climate-biomes',
        'icon': 'sprout',
        'lab_type': 'biome_elevation',
        'title': 'Climate Zones, Biomes & Elevation',
        'summary': 'How latitude and altitude work together to produce rainforests, deserts, grasslands, and snow peaks.',
        'minutes': 3,
        'example_countries': ['Brazil', 'Egypt', 'Canada', 'Iceland'],
        'sections': [
            {
                'heading': 'Three Main Latitude Belts',
                'body': (
                    'Between 23.44° N and 23.44° S lies the Tropical belt with strong year-round sunlight. '
                    'Between 23.44° and 66.56° sit the Temperate zones with four distinct seasons. Beyond 66.56° '
                    'are the Polar zones with long winters and midnight-sun summers.'
                ),
            },
            {
                'heading': 'Environmental Lapse Rate (Elevation)',
                'body': (
                    'Temperature drops roughly 6.5 °C for every 1,000 meters you climb! That explains why snow-capped '
                    'peaks like Mount Kilimanjaro and Chimborazo rise right near the Equator.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Where is solar radiation most direct across the year?',
                'options': ['Between the Tropics (23.44° N to 23.44° S)', 'At the North Pole', 'At the South Pole', 'Inside the Arctic Circle'],
                'correct': 'Between the Tropics (23.44° N to 23.44° S)',
                'explanation': 'The Sun passes directly overhead between the Tropics of Cancer and Capricorn.',
            },
            {
                'question': 'Why does snow stay on Mount Kilimanjaro near the Equator?',
                'options': ['Air cools with higher elevation', 'Longitude cools Africa', 'Ocean currents freeze peaks', 'It sits at the South Pole'],
                'correct': 'Air cools with higher elevation',
                'explanation': 'At 5,895 m high, average temperatures are well below freezing despite equatorial latitude.',
            },
            {
                'question': 'Which zone typically experiences four distinct seasons?',
                'options': ['Temperate zone', 'Polar zone', 'Equatorial zone', 'Abyssal zone'],
                'correct': 'Temperate zone',
                'explanation': 'Temperate zones sit between the Tropics and Polar Circles (23.44°–66.56°).',
            },
        ],
    },
    {
        'slug': 'timezones-rotation',
        'icon': 'clock',
        'lab_type': 'world_clock',
        'title': 'Time Zones & Earth’s Rotation',
        'summary': 'Why every 15° of longitude equals one hour of solar time — and why east greets sunrise first.',
        'minutes': 3,
        'example_countries': ['United Kingdom', 'Japan', 'United States', 'India'],
        'sections': [
            {
                'heading': '360° ÷ 24 Hours = 15° per Hour',
                'body': (
                    'Earth rotates 360° every 24 hours, so solar noon sweeps westward at 15° of longitude per hour. '
                    'Global time zones are indexed against UTC (Coordinated Universal Time) along the Prime Meridian.'
                ),
            },
            {
                'heading': 'East Is Ahead, West Is Behind',
                'body': (
                    'Because Earth rotates eastward, Tokyo (UTC+9) experiences sunrise hours before London (UTC+0), '
                    'while New York (UTC−5 in standard time) trails behind London.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Roughly how many degrees of longitude correspond to 1 hour of rotation?',
                'options': ['15°', '45°', '90°', '180°'],
                'correct': '15°',
                'explanation': '360° divided by 24 hours equals 15° per hour.',
            },
            {
                'question': 'If it is 12:00 UTC in London, what time is it in Tokyo (UTC+9)?',
                'options': ['9:00 PM (21:00)', '3:00 AM (03:00)', '12:00 midnight', '6:00 AM (06:00)'],
                'correct': '9:00 PM (21:00)',
                'explanation': 'Adding 9 hours to 12:00 yields 21:00 (9:00 PM).',
            },
            {
                'question': 'Which direction sees sunrise earlier?',
                'options': ['East', 'West', 'North', 'South'],
                'correct': 'East',
                'explanation': 'Earth spins from west to east, bringing eastern longitudes into daylight first.',
            },
        ],
    },
    {
        'slug': 'population-density',
        'icon': 'users',
        'lab_type': 'density_dots',
        'title': 'Population, Area & Density',
        'summary': 'Compare total population with population density using visual 1 km² dot grids.',
        'minutes': 2,
        'example_countries': ['Singapore', 'Canada', 'India', 'Australia'],
        'sections': [
            {
                'heading': 'Population Density = People ÷ Land Area',
                'body': (
                    'Total population counts everyone in a country. Density measures crowding: how many people live '
                    'in an average square kilometer (km²).'
                ),
            },
            {
                'heading': 'Geography Concentrates People',
                'body': (
                    'Australia and Canada have enormous territory, yet most residents cluster along mild coastlines '
                    'and fertile corridors—leaving arid outback and Arctic tundra sparsely populated.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'How is population density calculated?',
                'options': ['Population ÷ land area', 'Land area × cities', 'Population − area', 'GDP ÷ latitude'],
                'correct': 'Population ÷ land area',
                'explanation': 'Density reveals how tightly packed residents are per km².',
            },
            {
                'question': 'Which country usually has much higher density?',
                'options': ['A small city-state with millions of people', 'A giant country covered in desert and tundra'],
                'correct': 'A small city-state with millions of people',
                'explanation': 'Singapore’s limited land area creates one of the world’s highest densities.',
            },
            {
                'question': 'Why do most Australians live near the coast?',
                'options': ['The interior outback is arid', 'There is no land inland', 'Coasts are frozen', 'The Equator blocks travel'],
                'correct': 'The interior outback is arid',
                'explanation': 'Water access, moderate climates, and fertile soils attract coastal settlement.',
            },
        ],
    },
    {
        'slug': 'landforms-people',
        'icon': 'mountain',
        'lab_type': 'rain_shadow_lab',
        'title': 'Rivers, Rain Shadows & Settlement',
        'summary': 'How deltas nourish farms, fjords shape harbors, and mountain ridges control rainfall.',
        'minutes': 3,
        'example_countries': ['Egypt', 'India', 'Chile', 'Peru'],
        'sections': [
            {
                'heading': 'Deltas & River Valleys',
                'body': (
                    'Slowing rivers deposit nutrient-rich silt forming deltas like the Nile and Ganges–Brahmaputra. '
                    'These flat alluvial plains provide fresh water, fertile soils, and trade access.'
                ),
            },
            {
                'heading': 'Mountains & Rain Shadows',
                'body': (
                    'When moist ocean air hits tall ranges like the Andes or Himalayas, it climbs, cools, and drops '
                    'rain on the windward slope. Dry descending air leaves a desert rain shadow on the leeward side.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Why are river deltas historically dense farming regions?',
                'options': ['Fertile silt, fresh water, and flat transport', 'Zero rainfall all year', 'High glacial elevation', 'No flood risk'],
                'correct': 'Fertile silt, fresh water, and flat transport',
                'explanation': 'Deposited sediments renew soil nutrients for intensive agriculture.',
            },
            {
                'question': 'What is the dry zone on the leeward side of a mountain range called?',
                'options': ['Rain shadow', 'Archipelago', 'Delta', 'Fjord'],
                'correct': 'Rain shadow',
                'explanation': 'Most moisture condenses on the windward side before air crosses the ridge.',
            },
            {
                'question': 'Which mountain range forms a natural northern barrier for India?',
                'options': ['The Himalayas', 'The Alps', 'The Rockies', 'The Andes'],
                'correct': 'The Himalayas',
                'explanation': 'The Himalayas rise from the collision of the Indian and Eurasian plates.',
            },
        ],
    },
    {
        'slug': 'earth-core-atmosphere',
        'icon': 'atom',
        'lab_type': 'atmosphere_mini',
        'title': 'Earth’s Magnetic Core, Rotation & Atmosphere',
        'summary': 'How liquid iron–nickel convection protects Earth’s atmosphere and why air has five distinct layers.',
        'minutes': 4,
        'example_countries': ['Iceland', 'Norway', 'Canada', 'Japan'],
        'sections': [
            {
                'heading': 'The Geodynamo & Rotation',
                'body': (
                    'Earth’s liquid iron–nickel outer core generates a protective magnetic field through convection '
                    'twisted by our planet’s rotation (Coriolis effect). Core–mantle coupling creates subtle '
                    'millisecond-scale shifts in day length over decades.'
                ),
            },
            {
                'heading': 'Atmosphere Gas Breakdown',
                'body': (
                    'Dry air is ~78.08% nitrogen (N₂), ~20.95% oxygen (O₂), ~0.93% argon (Ar), and ~0.04% carbon dioxide (CO₂), '
                    'plus variable water vapor (0–4%). Visit Earth Systems Studio (/earth) for the full interactive lab!'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Which layer produces Earth’s global magnetic field?',
                'options': ['Liquid outer core', 'Solid crust', 'Stratosphere', 'Mesosphere'],
                'correct': 'Liquid outer core',
                'explanation': 'Convecting molten iron–nickel twisted by Earth’s rotation creates the geodynamo.',
            },
            {
                'question': 'Which gas makes up roughly 78% of dry air?',
                'options': ['Nitrogen (N₂)', 'Oxygen (O₂)', 'Argon (Ar)', 'Carbon dioxide (CO₂)'],
                'correct': 'Nitrogen (N₂)',
                'explanation': 'Nitrogen dominates Earth’s atmosphere at ~78.08% by dry volume.',
            },
            {
                'question': 'Which layer contains the protective ozone layer?',
                'options': ['Stratosphere', 'Troposphere', 'Mesosphere', 'Exosphere'],
                'correct': 'Stratosphere',
                'explanation': 'Ozone peaks between ~20 and 30 km high inside the stratosphere.',
            },
        ],
    },
    {
        'slug': 'resources-global-economy',
        'icon': 'briefcase',
        'lab_type': 'economy_sectors',
        'title': 'Natural Resources, Agriculture & Global Economy',
        'summary': 'Understand primary, secondary, and tertiary economic sectors using live World Bank data.',
        'minutes': 3,
        'example_countries': ['Australia', 'Germany', 'Brazil', 'Singapore'],
        'sections': [
            {
                'heading': 'Three Economic Sectors',
                'body': (
                    'Geographers divide economies into Primary (agriculture, mining, fishing), Secondary (manufacturing, '
                    'construction, energy), and Tertiary (services: tech, finance, healthcare, education, tourism).'
                ),
            },
            {
                'heading': 'Resources Shape Trade',
                'body': (
                    'Resource-rich countries export raw materials like iron ore, lithium, petroleum, or soybeans '
                    '(Australia, Chile, Brazil). Land-limited hubs like Singapore and Japan specialize in advanced '
                    'manufacturing, semiconductors, shipping, and global services.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Mining lithium and growing wheat belong to which economic sector?',
                'options': ['Primary (agriculture & extraction)', 'Secondary (manufacturing)', 'Tertiary (services)'],
                'correct': 'Primary (agriculture & extraction)',
                'explanation': 'Primary industries harvest raw materials directly from Earth’s land, soil, or sea.',
            },
            {
                'question': 'Which sector usually produces the largest share of GDP in high-income economies?',
                'options': ['Services (tertiary)', 'Agriculture (primary)', 'Forestry only'],
                'correct': 'Services (tertiary)',
                'explanation': 'Finance, software, healthcare, education, and trade typically generate 60–80%+ of GDP.',
            },
            {
                'question': 'What does “arable land” measure in World Bank data?',
                'options': ['Land suitable for growing crops', 'Total desert area', 'Offshore coral reefs', 'Urban highway mileage'],
                'correct': 'Land suitable for growing crops',
                'explanation': 'Arable land measures the percentage of total land area planted or ready for temporary crops.',
            },
        ],
    },
]

LEARN_TOPICS_BY_SLUG = {t['slug']: t for t in LEARN_TOPICS}


def get_topic(slug):
    return LEARN_TOPICS_BY_SLUG.get(slug)
