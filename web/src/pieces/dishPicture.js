// Finds the picture for a dish.
// The pictures are our own, made with 3D software, one for each dish name. They are not photos of the restaurant's food.

// "Masala Dosa (Large)" -> "/dishes/masala-dosa.webp". Everything from the first bracket is left out.
export function dishPicture(dishName) {
  const name = dishName.split('(')[0].trim().toLowerCase().replace(/[^a-z0-9]+/g, '-')
  return `/dishes/${name}.webp`
}

// Put this on <img onError={hidePicture}>, so a name without a picture shows a plain grey box.
export function hidePicture(event) {
  event.currentTarget.onerror = null
  event.currentTarget.src =
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 4 3'%3E%3Cpath fill='%23e9eeea' d='M0 0h4v3H0z'/%3E%3C/svg%3E"
}

// One dish for each cuisine, for the round pictures in Browse and for "What kind of food?"
export const CUISINE_DISH = {
  'North Indian': 'Paneer Butter Masala',
  'South Indian': 'Medu Vada',
  Biryani: 'Veg Dum Biryani',
  Chinese: 'Veg Hakka Noodles',
  'Street Food': 'Pani Puri',
  Desserts: 'Rasmalai',
  Healthy: 'Quinoa Salad',
  Seafood: 'Prawn Curry',
}
