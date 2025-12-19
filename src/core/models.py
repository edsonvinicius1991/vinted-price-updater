from dataclasses import dataclass
from typing import Optional

@dataclass
class VintedItem:
    """
    Representa um item do Vinted.
    
    Attributes:
        item_id (str): ID único do item no Vinted.
        title (str): Título do anúncio.
        current_price (float): Preço atual do item.
        url (str): URL direta para o item.
        new_price (Optional[float]): Novo preço calculado após desconto.
    """
    item_id: str
    title: str
    current_price: float
    url: str
    new_price: Optional[float] = None
