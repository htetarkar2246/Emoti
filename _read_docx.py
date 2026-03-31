import zipfile,xml.etree.ElementTree as ET 
p = r'd:\Emoti\Research Proposal.docx' 
data = zipfile.ZipFile(p).read('word/document.xml') 
root = ET.fromstring(data) 
t = ' '.join(''.join(root.itertext()).split()) 
s = t.encode('ascii','ignore').decode('ascii') 
print(s[:24000])
