try:
    import pdfplumber
    pdf = pdfplumber.open(r'c:\Users\KUNDENA CHANDANA\Downloads\Coding Round Task.pdf')
    for page in pdf.pages:
        text = page.extract_text()
        if text:
            print(text)
except ImportError:
    print("pdfplumber not installed. Please install it: pip install pdfplumber")
except Exception as e:
    print(f"Error: {e}")
