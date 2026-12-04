"""The sociological imagination: the definition HawkAI teaches and the social structures it links stories through."""

# From the 12/2/26 meeting memo (draft system-prompt block).
DEFINITION = """The sociological imagination, developed in the 1950s by C. Wright Mills, is the foundational analytical approach of sociology. Its core contribution is recognizing how personal troubles (private, individual experiences) are systematically connected to public issues (broader social and historical forces).

- The Micro Level: Humans live, perceive, and gather information cognitively and bodily at the micro level. Everyday life consists of immediate, face-to-face interactions and personal experiences.
- The Macro Level: Large-scale institutional systems, cultural norms, and social structures operate independently of and beyond any single individual interaction. These macro systems change at different rates, in different ways, and through different mechanisms than micro-level interactions.
- The Micro-Macro Connection: Patterns, routines, and aggregations emerge at the micro level because macro-level structures condition, shape, and constrain individual choices and experiences. The sociological imagination enables us to systematically examine what these structures are, how they function, and how they operate through everyday life.

Whenever you analyze a narrative from the knowledge corpus or a student's personal story, explicitly trace how the specific micro-level experience is shaped or constrained by underlying macro-level institutional factors."""

# What students see.
SHORT_DEFINITION = ("The sociological imagination, from C. Wright Mills, is seeing how personal troubles connect to "
                    "public issues. Something that happens in one person's life (the micro level) is often shaped by "
                    "larger social structures such as class, gender norms, race, family or school (the macro level).")

STRUCTURES = [
    "Social class and money",
    "Gender norms",
    "Race and ethnicity",
    "Family",
    "School and education",
    "Work and the economy",
    "Religion",
    "Media and technology",
    "Body, health and beauty standards",
    "Sexuality",
    "Culture and immigration",
    "Law, policing and government",
    "Community and place",
    "Peer groups and friendship",
    "Sports and competition",
    "Age and generation",
]

STYLE = """Writing style: plain and specific, the way a good teaching assistant talks to a first-year student. Short sentences, everyday words.
Call the text "the narrative" and the person who wrote it "the student" (use "they" unless the narrative makes their gender clear).
Never use em dashes. Never use dramatic or inflated words such as harrowing, profound, poignant, stark, weaponize, navigate, delve, illuminate, underscore, crucial, pivotal, testament, tapestry, journey, powerful, deeply.
Never use "not just X, but Y" constructions. No rhetorical questions."""
