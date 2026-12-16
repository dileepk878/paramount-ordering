"""Malayalam names, built word by word. Please have someone check them; edit in admin."""
WORDS = dict(p.split(":") for p in """Beef:ബീഫ് Chilli:ചില്ലി Gravy:ഗ്രേവി Kondattam:കൊണ്ടാട്ടം Chukka:ചുക്ക Fry:ഫ്രൈ Masala:മസാല
Roast:റോസ്റ്റ് Pepper:പെപ്പർ Dry:ഡ്രൈ Kadai:കടായ് Butter:ബട്ടർ Manchurian:മഞ്ചൂരിയൻ Garlic:ഗാർലിക് Varutharachathu:വറുത്തരച്ചത്
Mutton:മട്ടൻ Kuruma:കുറുമ Fish:ഫിഷ് Pollichathu:പൊള്ളിച്ചത് Fahim:ഫഹം Curry:കറി Prawns:ചെമ്മീൻ Koonthal:കൂന്തൾ Kuzhi:കുഴി
Mandhi:മന്തി Rice:റൈസ് Al:അൽ Tharbi:തർബി Chicken:ചിക്കൻ Biryani:ബിരിയാണി Egg:എഗ്ഗ് Veg:വെജ് Mushroom:മഷ്റൂം Paneer:പനീർ
Kerala:കേരള Porotta:പൊറോട്ട Wheat:ഗോതമ്പ് Nool:നൂൽ Chappathi:ചപ്പാത്തി Tandoori:തന്തൂരി Roti:റൊട്ടി Naan:നാൻ Kulcha:കുൽച്ച
Kuboos:കുബ്ബൂസ് Pathiri:പത്തിരി Tea:ചായ Black:ബ്ലാക്ക് Nescafe:നെസ്കഫേ Coffee:കോഫി Boost:ബൂസ്റ്റ് Horlicks:ഹോർലിക്സ് Hot:ഹോട്ട്
Badam:ബദാം Lime:ലൈം Ginger:ഇഞ്ചി Cucumber:കുക്കുമ്പർ Juice:ജ്യൂസ് Beetroot:ബീറ്റ്റൂട്ട് Carrot:കാരറ്റ് Mixed:മിക്സഡ് Green:ഗ്രീൻ
Apple:ആപ്പിൾ Mojito:മൊഹിറ്റോ Blue:ബ്ലൂ Lagoon:ലഗൂൺ Lemon:ലെമൺ Mint:മിന്റ് Passion:പാഷൻ Fruit:ഫ്രൂട്ട് Orange:ഓറഞ്ച്
Watermelon:തണ്ണിമത്തൻ Litchi:ലിച്ചി Kiwi:കിവി Spanish:സ്പാനിഷ് Delight:ഡിലൈറ്റ് Currant:കറന്റ് Shake:ഷേക്ക് Strawberry:സ്ട്രോബെറി
Butterscotch:ബട്ടർസ്കോച്ച് Vanilla:വാനില Pista:പിസ്ത Chocolate:ചോക്ലേറ്റ് Mango:മാംഗോ Dates:ഈന്തപ്പഴം Oreo:ഓറിയോ
Tender:ഇളനീർ Coconut: Avocado:അവക്കാഡോ Snickers:സ്നിക്കേഴ്സ് Avil:അവിൽ Milk:മിൽക്ക് Special:സ്പെഷ്യൽ Anar:അനാർ Chikku:ചിക്കു
Pineapple:പൈനാപ്പിൾ Musambi:മുസംബി Grape:മുന്തിരി Cocktail:കോക്ടെയിൽ Guava:പേരക്ക Shamam:ഷമാം Papaya:പപ്പായ""".split())
CATEGORIES = {"mandhi": "മന്തിയും ബിരിയാണിയും", "chinese": "ചൈനീസ് & സ്പെഷ്യൽ", "breads": "പൊറോട്ടയും റൊട്ടിയും",
              "drinks": "പാനീയങ്ങൾ"}


def name(english):
    words = english.split()
    if not all(w in WORDS for w in words):
        return ""
    return " ".join(WORDS[w] for w in words if WORDS[w])


def fill(Category, Item):
    for c in Category.objects.filter(name_ml="", slug__in=CATEGORIES):
        c.name_ml = CATEGORIES[c.slug]
        c.save(update_fields=["name_ml"])
    for i in Item.objects.filter(name_ml=""):
        i.name_ml = name(i.name)
        i.save(update_fields=["name_ml"])
