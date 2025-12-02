from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin

app = Flask(__name__)
CORS(app)

def highlight_text(html_content, find_word):
    """
    Highlights the 'find_word' in yellow inside the HTML content.
    """
    if not find_word or not html_content:
        return html_content
    # Regex to find the word (case insensitive) and wrap in <mark>
    pattern = re.compile(f"({re.escape(find_word)})", re.IGNORECASE)
    return pattern.sub(r'<mark style="background-color: #ffeeba; color: black; padding: 2px; border-radius: 2px;">\1</mark>', html_content)

def clean_html(soup_element, base_url):
    """
    Cleans HTML but PRESERVES formatting/styles AND Forms.
    """
    if not soup_element:
        return ""
    
    # 1. Fix relative URLs for images, links, AND FORM ACTIONS
    for tag in soup_element.find_all(['img', 'a', 'link', 'form']):
        if tag.has_attr('src'):
            tag['src'] = urljoin(base_url, tag['src'])
        if tag.has_attr('href'):
            tag['href'] = urljoin(base_url, tag['href'])
        if tag.name == 'form' and tag.has_attr('action'):
            tag['action'] = urljoin(base_url, tag['action'])

    # 2. Remove only truly useless/dangerous elements. 
    # WE KEPT: form, select, option, input, button (so dropdowns work)
    for tag in soup_element(["script", "iframe", "nav", "footer", "aside"]):
        tag.decompose()
        
    return soup_element

def clean_hawramani_content(soup_content):
    """
    Advanced cleaner: Removes English headers/Permalinks but KEEPS the Arabic Title, Yellow Background, and Dropdowns.
    """
    if not soup_content:
        return None

    # NOTE: We removed the block that deleted 'search_dictionaries' to keep the dropdown.

    # 1. Remove "Entries on..." English preamble safely
    # We look for text nodes matching the pattern, then remove their parent if it's a small block
    entry_pattern = re.compile(r"Entries on .* in \d+ Arabic dictionaries")
    for text_node in soup_content.find_all(text=entry_pattern):
        parent = text_node.parent
        # Only delete if it's a small container (prevents deleting the whole definition wrapper)
        if len(parent.get_text(strip=True)) < 500:
            parent.decompose()

    # 2. Clean the Yellow Headers (remove English & Links, keep Arabic)
    for div in soup_content.find_all('div'):
        div_text = div.get_text(strip=True)
        
        # We only clean DIVs that look like HEADERS (contain Permalink AND are relatively short)
        if ("Permalink" in div_text or "الرابط القصير" in div_text) and len(div_text) < 600:
            
            # A. Remove actual link elements
            for tag in div.find_all(['a']):
                tag.decompose()

            # B. Remove English text and URLs from the visible text
            for text_node in div.find_all(text=True):
                # Regex matches English letters, numbers, and brackets associated with English titles
                if re.search(r'[a-zA-Z]', text_node):
                    new_text = re.sub(r'[a-zA-Z0-9\(\)\[\]\.,\-\?:/]+', '', text_node)
                    new_text = new_text.replace("Permalink", "").replace("الرابط القصير إلى هذا الباب", "")
                    text_node.replace_with(new_text)

    return soup_content

@app.route('/')
def home():
    return "MAAJIM Backend is running!"

@app.route('/scrape', methods=['GET'])
def scrape_definitions():
    hawramani_query = request.args.get('word', '')
    almougem_query = request.args.get('context', '') 
    find_query = request.args.get('find', '')

    results = {}
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }

    # --- SOURCE 1: Hawramani ---
    if hawramani_query:
        try:
            url = f"https://arabiclexicon.hawramani.com/search/{hawramani_query}"
            response = requests.get(url, headers=headers, timeout=5)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Styles
            styles_html = ""
            for style in soup.find_all(['style', 'link']):
                if style.name == 'link' and 'stylesheet' in style.get('rel', []):
                    if style.has_attr('href'):
                        style['href'] = urljoin(url, style['href'])
                    styles_html += str(style)
                elif style.name == 'style':
                    styles_html += str(style)

            # Content
            content = soup.find('div', class_='entry-content') or \
                    soup.find('div', id='content') or \
                    soup.find('article')

            if content:
                clean_content = clean_html(content, url)
                clean_content = clean_hawramani_content(clean_content)
                
                html_str = clean_content.decode_contents()
                if find_query:
                    html_str = highlight_text(html_str, find_query)

                final_html = styles_html + "<div class='hawramani-wrapper' style='direction: rtl; text-align: right;'>" + html_str + "</div>"
                results['hawramani'] = final_html
            else:
                results['hawramani'] = f"<p>No definition found for '{hawramani_query}'.</p>"

        except Exception as e:
            results['hawramani'] = f"<p style='color:red'>Error: {str(e)}</p>"
    else:
        results['hawramani'] = ""

    # --- SOURCE 2: Almougem ---
    if almougem_query:
        try:
            url_al = f"https://almougem.com/search.php?mdatabase=lmougem&query={almougem_query}"
            response_al = requests.get(url_al, headers=headers, timeout=5)
            response_al.encoding = 'utf-8' 
            soup_al = BeautifulSoup(response_al.text, 'html.parser')

            styles_al = ""
            for style in soup_al.find_all(['style', 'link']):
                if style.name == 'link' and 'stylesheet' in style.get('rel', []):
                    if style.has_attr('href'):
                        style['href'] = urljoin(url_al, style['href'])
                    styles_al += str(style)
                elif style.name == 'style':
                    styles_al += str(style)

            content_al = soup_al.find('div', class_='col-md-9') or \
                        soup_al.find('table') or \
                        soup_al.find('body')

            if content_al:
                clean_content_al = clean_html(content_al, url_al)
                html_str = clean_content_al.decode_contents()
                
                if find_query:
                    html_str = highlight_text(html_str, find_query)
                
                final_html_al = styles_al + "<div class='almougem-wrapper' style='direction: rtl;'>" + html_str + "</div>"
                results['almougem'] = final_html_al
            else:
                results['almougem'] = f"<p>No results found for '{almougem_query}'.</p>"

        except Exception as e:
            results['almougem'] = f"<p style='color:red'>Error: {str(e)}</p>"
    else:
        results['almougem'] = ""

    return jsonify(results)

if __name__ == '__main__':
    app.run(debug=True, port=5000)