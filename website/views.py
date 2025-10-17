from flask import Blueprint, render_template, redirect, url_for, request
from .products import products
import nltk
from nltk.stem import WordNetLemmatizer
from gensim.models import FastText
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
import pickle
import numpy as np 
from datetime import datetime

nltk.download('wordnet', quiet=True)
lemmatizer = WordNetLemmatizer()
def calculate_jaccard(set1, set2):
    if not set1 or not set2:
        return 0.0
    intersection = len(set1.intersection(set2))
    union = len(set1.union(set2))
    return intersection / union

ft_model = FastText.load('fasttext_model.bin')
with open('logistic_regression_model.pkl', 'rb') as f:
    lr_model = pickle.load(f)
with open('tfidf_vectorizer.pkl', 'rb') as f:
    tfidf_vectorizer = pickle.load(f)


def vectorize_text(text, model, vectorizer):
    words = text.split()
    tfidf_weights = vectorizer.transform([text]).toarray()[0]
    feature_names = vectorizer.get_feature_names_out()
    weighted_vectors = []
    for word in words:
        if word in feature_names:
            try:
                weighted_vectors.append(model.wv[word] * tfidf_weights[feature_names.tolist().index(word)])
            except KeyError:
                pass
    if len(weighted_vectors) > 0:
        return sum(weighted_vectors) / len(weighted_vectors)
    else:
        return np.zeros(model.vector_size)

def generate_recommendation_label(review_title, review_description):
    full_text = f"{review_title} {review_description}"
    
    review_vector = vectorize_text(full_text.lower(), ft_model, tfidf_vectorizer)
    
    review_vector_2d = review_vector.reshape(1, -1)

    prediction = lr_model.predict(review_vector_2d)[0]
    probabilities = lr_model.predict_proba(review_vector_2d)[0]
    
    confidence_score = probabilities[1] * 100 
    
    if prediction == 1:
        recommended_label = '1'
        display_text = "Recommended"
    else:
        recommended_label = '0'
        display_text = "Not Recommended"
        
    return {
        'suggested_label': recommended_label,
        'display_text': display_text,
        'confidence_score': f"{confidence_score:.2f}%"
    }

product_reviews = []
review_id_counter = 1

views = Blueprint('views', __name__)
@views.route('/')
def home():
    return render_template("products.html", products=products)

@views.route('/products')
def products_page():
    return render_template("products.html", products=products)

@views.route('/product/<product_id>')
def product_detail(product_id):
    product = next((item for item in products if item["_id"] == product_id), None)
    if product:
        current_reviews = [
            r for r in product_reviews if r['product_id'] == product_id
        ]
        new_review_url = url_for('views.new_review', product_id=product_id)
        return render_template("product_detail.html", 
                               product=product,
                               reviews=current_reviews,
                               new_review_url=new_review_url)
    else:
        return "Product not found", 404
    
@views.route('/search')
def search_items():
    query = request.args.get('q', '').strip()
    
    if not query:
        return render_template('search_results.html', query=query, matched_count=0, results=[])


    query_tokens = query.lower().split()
    normalized_query_tokens = [lemmatizer.lemmatize(word) for word in query_tokens]
    query_set = set(normalized_query_tokens)
    
    matched_results = []

    for product in products:
        searchable_string = f"{product.get('name', '')} {product.get('category', '')} {product.get('description', '')}"
        
        product_tokens = [lemmatizer.lemmatize(word) for word in searchable_string.lower().split()]
        product_set = set(product_tokens)
        
        score = calculate_jaccard(query_set, product_set)
        
        if score > 0:
            product['score'] = score
            matched_results.append(product)


    matched_results.sort(key=lambda x: x['score'], reverse=True)
    
    matched_count = len(matched_results)
    
    return render_template('search_results.html', 
                           query=query, 
                           matched_count=matched_count, 
                           results=matched_results)

@views.route('/product/<product_id>/review/new', methods=['GET'])
def new_review(product_id):

    product = next((item for item in products if item["_id"] == product_id), None)
    if product:
        review_title = request.args.get('review_title', '')
        review_description = request.args.get('review_description', '')
        rating_value = request.args.get('rating', '5') 
        
        suggested_data = None
        
        return render_template("review_form.html", 
                               product=product,
                               review_title=review_title,
                               review_description=review_description,
                               rating=rating_value, 
                               suggested_data=suggested_data) 
    else:
        return "Product not found", 404

@views.route('/product/<product_id>/review/confirm', methods=['POST'])
def submit_review(product_id):
    global review_id_counter
    
    review_title = request.form.get('review_title', '').strip()
    review_description = request.form.get('review_description', '').strip()
    rating = request.form.get('rating')
    
    if 'suggested_label' not in request.form:
        suggested_data = generate_recommendation_label(review_title, review_description)
        
        return render_template("review_form.html", 
                               product=next((item for item in products if item["_id"] == product_id), None),
                               review_title=review_title,
                               review_description=review_description,
                               rating=rating,
                               suggested_data=suggested_data)

    else:
        final_recommend_ind = request.form.get('final_recommend_ind')
        
        new_review_entry = {
            '_id': str(review_id_counter),
            'product_id': product_id,
            'title': review_title,
            'description': review_description,
            'rating': int(rating),
            'recommended_ind': int(final_recommend_ind),
            'date': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        product_reviews.append(new_review_entry)
        review_id_counter += 1
        
        return redirect(url_for('views.review_detail', product_id=product_id, review_id=new_review_entry['_id']))

@views.route('/product/<product_id>/review/<review_id>')
def review_detail(product_id, review_id):
    product = next((item for item in products if item["_id"] == product_id), None)
    review = next((r for r in product_reviews if r['_id'] == review_id and r['product_id'] == product_id), None)
    
    if not product or not review:
        return "Review not found", 404

    return render_template(
        "review_detail.html",
        product=product,
        review=review
    )