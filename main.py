import matplotlib
matplotlib.use('Agg')

from flask import Flask, render_template, request, jsonify
import pathlib
import csv
import emoji
import pandas as pd
import os
import time
from deep_translator import GoogleTranslator

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import NoSuchElementException, ElementClickInterceptedException, StaleElementReferenceException

app = Flask(__name__)

# ---------------- Translation ----------------
def translate_to_english(text):
    try:
        return GoogleTranslator(source='auto', target='en').translate(text)
    except Exception:
        return text

# ---------------- Selenium Scraper ----------------
def scrape_data_selenium(shortcode, comment_limit=1000):
    output_path = pathlib.Path('post_data')
    output_path.mkdir(exist_ok=True)
    csv_name = output_path / f"{shortcode}.csv"
    field_names = ["post_shortcode", "commenter_username", "comment_text"]

    # Chrome options
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--log-level=3")

    driver = webdriver.Chrome(options=chrome_options)
    post_url = f"https://www.instagram.com/p/{shortcode}/"
    driver.get(post_url)
    time.sleep(5)  # wait for page to load

    # Accept cookies if popup exists
    try:
        accept_btn = driver.find_element(By.XPATH, "//button[text()='Accept']")
        accept_btn.click()
        time.sleep(2)
    except:
        pass

    # Click "Load more comments" until all are loaded
    while True:
        try:
            load_more = driver.find_element(
                By.XPATH,
                "//button[contains(text(),'View all')] | //button[contains(text(),'Load more comments')]"
            )
            driver.execute_script("arguments[0].scrollIntoView(true);", load_more)
            time.sleep(1)
            load_more.click()
            time.sleep(2)
        except (NoSuchElementException, ElementClickInterceptedException):
            break
        except StaleElementReferenceException:
            time.sleep(2)
            continue

    # Extract all comments
    comments_elements = driver.find_elements(By.XPATH, "//ul[contains(@class,'XQXOT')]/div/li/div/div/div/span")
    all_comments = []
    for elem in comments_elements:
        text = elem.text.strip()
        if text:
            all_comments.append(text)
            if len(all_comments) >= comment_limit:
                break

    # Extract post caption
    try:
        caption_elem = driver.find_element(By.XPATH, "//div[contains(@class,'C4VMK')]/span")
        caption_text = caption_elem.text.strip()
    except:
        caption_text = ""

    driver.quit()

    # Save comments + caption to CSV
    with open(csv_name, "w", encoding="utf-8", newline='') as post_file:
        post_writer = csv.DictWriter(post_file, fieldnames=field_names)
        post_writer.writeheader()

        if caption_text:
            post_writer.writerow({
                "post_shortcode": shortcode,
                "commenter_username": "Post_Caption",
                "comment_text": translate_to_english(caption_text)
            })

        for c in all_comments:
            post_writer.writerow({
                "post_shortcode": shortcode,
                "commenter_username": "Unknown",
                "comment_text": translate_to_english(emoji.demojize(c))
            })

    return csv_name, caption_text, len(all_comments)

# ---------------- Sentiment ----------------
def analyze_sentiment(csv_file):
    df = pd.read_csv(csv_file)
    df['comment_text'] = df['comment_text'].fillna("")

    from textblob import TextBlob
    df['text_polarity'] = df['comment_text'].apply(lambda text: TextBlob(str(text)).sentiment.polarity)
    df['sentiment'] = pd.cut(
        df['text_polarity'],
        [-1, -0.0000000001, 0.0000000001, 1],
        labels=["Negative", "Neutral", "Positive"]
    )

    positive = df[df['sentiment'] == "Positive"].shape[0]
    neutral = df[df['sentiment'] == "Neutral"].shape[0]
    negative = df[df['sentiment'] == "Negative"].shape[0]

    return positive, neutral, negative

# ---------------- Flask Routes ----------------
@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        shortcode = request.form["shortcode"]
        time.sleep(2)

        try:
            csv_file, post_description, total_comments = scrape_data_selenium(shortcode)
            print(f"[DEBUG] Scraped {total_comments} comments for post {shortcode}")
        except Exception as e:
            return jsonify({"error": f"Failed to scrape post: {e}"})

        positive, neutral, negative = analyze_sentiment(csv_file)

        response = {
            "post_description": post_description,
            "total_comments": total_comments,
            "positive": positive,
            "neutral": neutral,
            "negative": negative
        }

        return jsonify(response)

    return render_template("home.html")

if __name__ == "__main__":
    app.run(debug=True)
