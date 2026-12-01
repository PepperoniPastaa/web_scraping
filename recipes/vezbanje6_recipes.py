from bs4 import BeautifulSoup
from curl_cffi import requests
import json
from sqlmodel import Session, select, Column, Field, create_engine, SQLModel
from html.parser import HTMLParser
from pathlib import Path
from tinydb import TinyDB, Query



class Recipe(SQLModel, table=True):
    id: int = Field(default=None, primary_key=True)
    source_url: str = Field (unique=True, index=True)
    name: str | None = None
    author: str | None = None
    description: str | None = None
    category: str | None = None
    cuisine: str | None = None
    ingredients: str | None = None
    calories: str | None = None
    protein: str | None = None
    fat: str | None = None
    rating: str | None = None

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "recipes.db"
engine = create_engine(f"sqlite:///{DB_PATH}")
SQLModel.metadata.create_all(engine)

with TinyDB(str(BASE_DIR / "recipes_tiny.json"), indent=4) as db:
    with Session(engine) as session:
        all_recipes = session.exec(select(Recipe)).all()
        for recipe in all_recipes:
            recipe_dict = recipe.model_dump()
            recipe_dict["category"] = json.loads(recipe_dict["category"] or "null") 
            recipe_dict["cuisine"] = json.loads(recipe_dict["cuisine"] or "null")
            recipe_dict["ingredients"] = json.loads(recipe_dict["ingredients"] or "null")

            db.upsert(
                recipe_dict,
                Query().source_url == recipe_dict["source_url"]
            )
        print("Recipes in tinydb:", len(db))
exit()



url = 'https://www.allrecipes.com/sitemap_1.xml'
http = requests.Session() 

def scrape(url):
    response = http.get(url, impersonate = 'chrome120', timeout=30)

    if response.status_code != 200:
        print("Failed to retrieve sitemap:", response.status_code)
        return []

    content = BeautifulSoup(response.text, 'xml')

    links = []

    for element in content.find_all('loc'):
        links.append(element.text)
    return links

product_links = scrape(url)
print ("Links found: ", len(product_links))
    



def scrape_recipe(url):
    response = http.get(url, impersonate = 'chrome120', timeout=30)

    if response.status_code != 200:
        print("Failed to retrieve recipe:", response.status_code)
        print("Faild URL:", url)
        return None

    soup = BeautifulSoup(response.text, 'html.parser')

    json_ld = soup.find_all('script', type='application/ld+json')
    if not json_ld:
        print("No JSON-LD found:", url)
        return None

    for element in json_ld:
        try:
            data = json.loads(element.string)

        except (json.JSONDecodeError, TypeError) as e:
            print("JSON decod failed:", e)
            continue
        if isinstance(data, list): 
            for item in data:
                if isinstance(item, dict) and 'Recipe' in item.get('@type', []):
                    data = item
                    break
            else:
                continue

        if isinstance(data, dict) and 'Recipe' in data.get('@type', []):
            author = data.get('author', [])
            nutrition = data.get('nutrition', {})
            rating = data.get('aggregateRating', {})

            recipe_dict = {
                "source_url": url,
                "name": data.get('name'),
                "author": author[0].get('name') if author else None,
                "description": data.get('description'),
                "category": data.get('recipeCategory'),
                "cuisine": data.get('recipeCuisine'),
                "ingredients": data.get('recipeIngredient'),
                "calories": nutrition.get('calories'),
                "protein": nutrition.get('proteinContent'),
                "fat": nutrition.get('fatContent'),
                "rating": rating.get('ratingValue')

            }
            return recipe_dict
    return None

recipes = []

scraped = 0
failed = 0
skipped = 0

with Session(engine) as session:
    existing_urls =set(session.exec(select(Recipe.source_url)).all())
    for index, link in enumerate(product_links, start=1):
        if link in existing_urls:
            skipped += 1
            continue
        recipe_dict = scrape_recipe(link)
        if recipe_dict is not None:
            recipe_dict["category"] = json.dumps(recipe_dict["category"])
            recipe_dict["cuisine"] = json.dumps(recipe_dict["cuisine"])
            recipe_dict["ingredients"] = json.dumps(recipe_dict["ingredients"])

            recipe = Recipe(**recipe_dict)
            session.add(recipe)
            recipes.append(recipe_dict)
            existing_urls.add(link)

            scraped += 1
        else:
            failed += 1

        if len(recipes) >= 20:
            session.commit()
            recipes.clear()

            print("Processed recipes:", index)
            print("Scraped recipes:", scraped)
            print("Failed recipes:", failed)
            print("Skipped recipes:", skipped)
            print("------------------------------------")

    session.commit()
    recipes.clear()

print("Scraping done. Total scraped recipes:", scraped, "Total failed recipes:", failed, "Total skipped recipes:", skipped)




       

