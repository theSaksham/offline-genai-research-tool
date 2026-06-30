#from langchain_community.llms import Ollama
from langchain_ollama import OllamaLLM

llm = Ollama(
    # model="mistral",
    model="protein-assistant",
    base_url="http://localhost:11434",
    temperature=0.1
)

response = llm.invoke("What is the function of the TP53 protein?")
print(response)
