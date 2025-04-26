
from typing import List


def tags_to_text(tags: List[str]):
    return " ".join(tags)
            
def text_to_tags(text:str):
    return list(filter(lambda tag: len(tag) > 0, text.split(" ")))