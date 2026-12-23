"""Structured K-8 interactive geography comprehension micro-lessons for /learn."""

LEARN_TOPICS = [
    {
        'slug': 'latitude-seasons',
        'icon': '🧭',
        'title': 'Latitude, Longitude & Seasons',
        'summary': 'How invisible lines on the globe explain sunlight, seasons, and where places sit.',
        'minutes': 2,
        'example_countries': ['Ecuador', 'Norway', 'Australia', 'Japan'],
        'sections': [
            {
                'heading': 'Two Sets of Invisible Lines',
                'body': (
                    'Latitude lines run east–west (side to side) and measure how far north or south a place is '
                    'from the Equator (0°). Longitude lines run north–south (pole to pole) and measure how far '
                    'east or west a place is from the Prime Meridian (0° in Greenwich, London).'
                ),
            },
            {
                'heading': 'Why Seasons Are Opposite',
                'body': (
                    "Earth is tilted by about 23.5°. In June, the Northern Hemisphere leans toward the Sun "
                    '(summer in Japan and Norway) while the Southern Hemisphere leans away (winter in Australia). '
                    'In December, the pattern flips!'
                ),
            },
            {
                'heading': 'Memory Trick',
                'body': 'Think of the rungs of a ladder: LATitude lines are FLAT and climb north or south from the Equator.',
            },
        ],
        'mini_quiz': [
            {
                'question': 'Which line splits Earth into the Northern and Southern Hemispheres?',
                'options': ['The Equator', 'The Prime Meridian', 'The International Date Line', 'The Arctic Circle'],
                'correct': 'The Equator',
                'explanation': 'The Equator sits at 0° latitude and divides Earth into north and south.',
            },
            {
                'question': 'When it is summer in Norway (Northern Hemisphere), what season is it in Australia?',
                'options': ['Winter', 'Summer', 'Spring', 'There are no seasons'],
                'correct': 'Winter',
                'explanation': "Because of Earth's tilt, the Southern Hemisphere has opposite seasons to the Northern Hemisphere.",
            },
            {
                'question': 'Which coordinates measure how far east or west a country is?',
                'options': ['Longitude', 'Latitude', 'Elevation', 'Radius'],
                'correct': 'Longitude',
                'explanation': 'Longitude lines run pole to pole and measure distance east or west from Greenwich (0°).',
            },
        ],
    },
    {
        'slug': 'borders-landlocked',
        'icon': '🗺️',
        'title': 'Continents, Islands & Landlocked Nations',
        'summary': 'Why coastlines matter for trade, weather, and travel — and how borders connect neighbors.',
        'minutes': 2,
        'example_countries': ['Switzerland', 'Bolivia', 'Japan', 'Brazil'],
        'sections': [
            {
                'heading': 'Coastlines vs. Landlocked',
                'body': (
                    'A landlocked country is completely surrounded by other countries with no direct ocean coastline. '
                    'Countries like Switzerland and Bolivia rely on rivers, roads, rail, and friendly neighbors '
                    'to reach seaports for shipping goods.'
                ),
            },
            {
                'heading': 'Islands & Archipelagos',
                'body': (
                    'An island nation has no land borders at all. When a country is made up of a chain or group '
                    'of many islands—like Japan, Indonesia, or the Philippines—it is called an archipelago.'
                ),
            },
            {
                'heading': 'Reading Border Networks',
                'body': (
                    'Knowing a country’s neighbors helps you build a mental map of the world. '
                    'For example, Brazil borders almost every country in South America—only Chile and Ecuador do not touch it!'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'What does it mean if a country is landlocked?',
                'options': [
                    'It has no direct ocean coastline',
                    'It is made entirely of islands',
                    'It sits on the Equator',
                    'It has no mountains',
                ],
                'correct': 'It has no direct ocean coastline',
                'explanation': 'Landlocked nations are surrounded on every side by land and other countries.',
            },
            {
                'question': 'What is a group or chain of islands called?',
                'options': ['Archipelago', 'Peninsula', 'Plateau', 'Delta'],
                'correct': 'Archipelago',
                'explanation': 'Japan and Indonesia are famous archipelagos made of thousands of islands.',
            },
            {
                'question': 'Which country must you pass through to travel overland from France to Portugal?',
                'options': ['Spain', 'Italy', 'Germany', 'Poland'],
                'correct': 'Spain',
                'explanation': 'France and Portugal both border Spain, which lies between them on the Iberian Peninsula.',
            },
        ],
    },
    {
        'slug': 'climate-biomes',
        'icon': '🌴',
        'title': 'Climate Zones & Biomes',
        'summary': 'How latitude shapes tropical rainforests, temperate forests, deserts, and icy poles.',
        'minutes': 2,
        'example_countries': ['Brazil', 'Egypt', 'Canada', 'Iceland'],
        'sections': [
            {
                'heading': 'Three Main Temperature Zones',
                'body': (
                    'Between the Tropic of Cancer (23.4°N) and Tropic of Capricorn (23.4°S) lies the Tropics, '
                    'where sunlight stays strong all year. Between 23.4° and 66.6° are the Temperate zones with '
                    'four changing seasons. Beyond 66.6° are the Polar zones with long icy winters.'
                ),
            },
            {
                'heading': 'Not Just Latitude!',
                'body': (
                    'Oceans, winds, and elevation also shape climate. That is why Mount Kilimanjaro has snow '
                    'near the Equator, and coastal countries often feel milder than inland areas at the same latitude.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Where is sunlight most direct all year long?',
                'options': ['In the Tropics (near the Equator)', 'At the North Pole', 'At the South Pole', 'Inside the Arctic Circle'],
                'correct': 'In the Tropics (near the Equator)',
                'explanation': 'The Sun shines most directly between 23.4°N and 23.4°S latitude.',
            },
            {
                'question': 'Why can a mountain near the Equator still have snow on top?',
                'options': ['Higher elevation is colder', 'Mountains are always polar', 'Rivers freeze it', 'Longitude blocks sunlight'],
                'correct': 'Higher elevation is colder',
                'explanation': 'Air cools as elevation rises—Mount Kilimanjaro in Tanzania reaches 5,895 m high!',
            },
            {
                'question': 'Which zone typically experiences four distinct seasons?',
                'options': ['Temperate zone', 'Polar zone', 'Equatorial zone', 'Deep ocean zone'],
                'correct': 'Temperate zone',
                'explanation': 'Temperate regions sit between the Tropics and the Polar circles (about 23.4° to 66.6°).',
            },
        ],
    },
    {
        'slug': 'timezones-rotation',
        'icon': '🕐',
        'title': "Time Zones & Earth's Rotation",
        'summary': 'Why it is morning in Tokyo while it is midnight in London.',
        'minutes': 2,
        'example_countries': ['United Kingdom', 'Japan', 'United States', 'India'],
        'sections': [
            {
                'heading': 'One Full Spin = 24 Hours',
                'body': (
                    'Earth spins 360° in 24 hours—that is 15° of longitude every hour. '
                    'To keep noon roughly when the Sun is highest, the world is split into time zones '
                    'measured relative to UTC (Coordinated Universal Time, near London).'
                ),
            },
            {
                'heading': 'East Is Ahead, West Is Behind',
                'body': (
                    'Because Earth rotates eastward, places to the east see sunrise first. '
                    'Tokyo (UTC+9) is 9 hours ahead of London (UTC+0), while New York (UTC-5 in winter) is 5 hours behind.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'About how many degrees does Earth rotate in 1 hour?',
                'options': ['15°', '45°', '90°', '180°'],
                'correct': '15°',
                'explanation': '360° divided by 24 hours equals 15° of longitude per hour.',
            },
            {
                'question': 'If it is 12:00 noon in London (UTC+0), roughly what time is it in Tokyo (UTC+9)?',
                'options': ['9:00 PM', '3:00 AM', '12:00 midnight', '6:00 AM'],
                'correct': '9:00 PM',
                'explanation': 'UTC+9 means Tokyo is 9 hours ahead of London: 12:00 + 9 hours = 21:00 (9:00 PM).',
            },
            {
                'question': 'Which direction sees the sunrise earlier?',
                'options': ['East', 'West', 'North', 'South'],
                'correct': 'East',
                'explanation': 'Earth rotates eastward, so eastern time zones greet the morning Sun earlier.',
            },
        ],
    },
    {
        'slug': 'population-density',
        'icon': '🏙️',
        'title': 'Population, Area & Density',
        'summary': 'Why a small country can feel far more crowded than a giant one.',
        'minutes': 2,
        'example_countries': ['Singapore', 'Canada', 'India', 'Australia'],
        'sections': [
            {
                'heading': 'Population Density = People ÷ Area',
                'body': (
                    'Population tells you how many people live in a country. Density tells you how closely '
                    'packed together they are: divide total population by land area (in km²).'
                ),
            },
            {
                'heading': 'Two Surprising Extremes',
                'body': (
                    'Canada and Australia have huge land areas but relatively low density because vast regions '
                    'are tundra or dry outback. Singapore is tiny in land area, so its city-state density is '
                    'thousands of people per km²!'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'How do geographers calculate population density?',
                'options': [
                    'Population divided by land area',
                    'Land area times number of cities',
                    'Population minus area',
                    'GDP divided by latitude',
                ],
                'correct': 'Population divided by land area',
                'explanation': 'Density shows the average number of people living in each square kilometer (or mile).',
            },
            {
                'question': 'Which country usually has HIGHER population density?',
                'options': [
                    'A small city-state with millions of residents',
                    'A huge country full of desert and tundra',
                ],
                'correct': 'A small city-state with millions of residents',
                'explanation': 'When many people share a small area—like Singapore—density skyrockets.',
            },
            {
                'question': 'Why do most Australians live near the coasts?',
                'options': [
                    'The interior outback is very dry and hot',
                    'There is no land in the middle',
                    'Coasts are always frozen',
                    'The Equator blocks travel inland',
                ],
                'correct': 'The interior outback is very dry and hot',
                'explanation': 'Water, mild weather, and farmland concentrate people along the coasts.',
            },
        ],
    },
    {
        'slug': 'landforms-people',
        'icon': '⛰️',
        'title': 'Landforms: Rivers, Mountains & Where People Live',
        'summary': 'How rivers feed cities, mountains shape rain, and geography guides history.',
        'minutes': 2,
        'example_countries': ['Egypt', 'India', 'Nepal', 'Peru'],
        'sections': [
            {
                'heading': 'Rivers Build Civilizations',
                'body': (
                    'For thousands of years, people settled beside rivers like the Nile, Ganges, and Yangtze '
                    'for fresh drinking water, fertile soil for farming, and easy transport by boat.'
                ),
            },
            {
                'heading': 'Mountains Act as Barriers & Weather Makers',
                'body': (
                    'Tall ranges like the Himalayas and Andes catch moist ocean air—causing heavy rain on one '
                    'side and drier rain shadows on the other. They also create natural borders between countries.'
                ),
            },
        ],
        'mini_quiz': [
            {
                'question': 'Why did ancient civilizations like Egypt grow right along the Nile River?',
                'options': [
                    'Fresh water, fertile soil, and transport',
                    'Rivers are always on top of mountains',
                    'Rivers block all sunlight',
                    'Deserts receive more rain than rivers',
                ],
                'correct': 'Fresh water, fertile soil, and transport',
                'explanation': 'Rivers supply water for drinking and farming plus natural trade highways.',
            },
            {
                'question': 'What is the drier side behind a tall mountain range called?',
                'options': ['Rain shadow', 'Archipelago', 'Delta', 'Tundra'],
                'correct': 'Rain shadow',
                'explanation': 'Clouds drop rain climbing one side of a mountain, leaving drier air on the other side.',
            },
            {
                'question': 'Which mountain range forms a natural northern barrier for India?',
                'options': ['The Himalayas', 'The Alps', 'The Rockies', 'The Andes'],
                'correct': 'The Himalayas',
                'explanation': 'The Himalayas contain Earth’s tallest peaks above sea level, including Mount Everest.',
            },
        ],
    },
]

LEARN_TOPICS_BY_SLUG = {t['slug']: t for t in LEARN_TOPICS}


def get_topic(slug):
    return LEARN_TOPICS_BY_SLUG.get(slug)
