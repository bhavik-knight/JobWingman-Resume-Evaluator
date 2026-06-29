import pymupdf  # PyMuPDF

doc = pymupdf.open("resume/Bhavik_Bhagat_2526_Dev_Resume.pdf")

links = []
for page_num, page in enumerate(doc, start=1):
    for link in page.get_links():
        if "uri" in link:
            links.append({"page": page_num, "url": link["uri"]})

for link in links:
    print(link)

