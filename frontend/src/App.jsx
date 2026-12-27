
import { useEffect, useRef, useState } from 'react'
import './App.css'

const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const categories = [
  'All', 'North Indian', 'South Indian', 'Chinese',
  'Biryani', 'Street Food', 'Healthy', 'Seafood', 'Desserts'
]

const getFoodEmoji = (cuisine) => {
  const emojis = {
    'North Indian': '🍛',
    'South Indian': '🥞',
    'Chinese': '🥡',
    'Biryani': '🍚',
    'Street Food': '🌮',
    'Healthy': '🥗',
    'Seafood': '🍤',
    'Desserts': '🍰'
  }
  return emojis[cuisine] || '🍽️'
}

async function readResponse(response) {
  const data = await response.json()

  if (!response.ok) {
    throw new Error(data.detail || data.message || 'Something went wrong')
  }

  if (typeof data === 'string') {
    try {
      return JSON.parse(data)
    } catch {
      return { message: data }
    }
  }

  return data
}

function App() {
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All')
  const [restaurants, setRestaurants] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [selectedRestaurant, setSelectedRestaurant] = useState(null)
  const [menu, setMenu] = useState([])
  const [menuLoading, setMenuLoading] = useState(false)
  const [menuError, setMenuError] = useState('')

  // OTP authentication
  const [showAuth, setShowAuth] = useState(false)
  const [authStep, setAuthStep] = useState('identifier')
  const [identifier, setIdentifier] = useState('')
  const [otp, setOtp] = useState('')
  const [selectedDiet, setSelectedDiet] = useState('veg')
  const [demoOtp, setDemoOtp] = useState('')
  const [authLoading, setAuthLoading] = useState(false)
  const [authError, setAuthError] = useState('')
  const [customerToken, setCustomerToken] = useState('')
  const [customer, setCustomer] = useState(null)

  const [authForm, setAuthForm] = useState({
    name: '',
    city: 'Bengaluru'
  })

  // Cart
  const [cartId, setCartId] = useState('')
  const [cartItems, setCartItems] = useState([])
  const [cartLoading, setCartLoading] = useState(false)
  const [cartError, setCartError] = useState('')
  const [showCart, setShowCart] = useState(false)
  const [pendingDish, setPendingDish] = useState(null)
  const [selectedQuantities, setSelectedQuantities] = useState({})

  // Checkout and orders
  const [showCheckout, setShowCheckout] = useState(false)
  const [deliveryAddress, setDeliveryAddress] = useState('')
  const [checkoutLoading, setCheckoutLoading] = useState(false)
  const [checkoutError, setCheckoutError] = useState('')
  const [orderPreview, setOrderPreview] = useState(null)
  const [orderConfirmation, setOrderConfirmation] = useState(null)
  const [trackedOrder, setTrackedOrder] = useState(null)
  const [orderMessage, setOrderMessage] = useState('')

  // Voice assistant
  const [isListening, setIsListening] = useState(false)
  const [voiceLoading, setVoiceLoading] = useState(false)
  const [voiceTranscript, setVoiceTranscript] = useState('')
  const [voiceReply, setVoiceReply] = useState('')
  const [voiceResults, setVoiceResults] = useState([])
  const [voiceError, setVoiceError] = useState('')
  const recognitionRef = useRef(null)

  const authHeaders = () => ({
    Authorization: `Bearer ${customerToken}`
  })

  // Speak a response using the browser's built-in text-to-speech.
  const speakResponse = (message) => {
    if (!('speechSynthesis' in window) || !message) return

    window.speechSynthesis.cancel()
    const speech = new SpeechSynthesisUtterance(message)
    speech.lang = 'en-IN'
    speech.rate = 1
    speech.pitch = 1
    window.speechSynthesis.speak(speech)
  }

  // Send the recognized speech to the existing Python assistant API.
  const handleVoiceRequest = async (message) => {
    if (!message.trim()) return

    setVoiceLoading(true)
    setVoiceError('')
    setVoiceReply('')
    setVoiceResults([])

    try {
      if (!customerToken) {
        setVoiceError('Please log in from the home page before talking to Twiggy Genie.')
        setAuthStep('identifier')
        setShowAuth(true)
        return
      }

      const response = await fetch(`${API}/api/assistant/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders()
        },
        body: JSON.stringify({ message: message.trim() })
      })

      const data = await readResponse(response)
      const reply = data.reply || 'Here are your food recommendations.'
      const results = data.restaurants || []

      setVoiceReply(reply)
      setVoiceResults(results)

      if (results.length > 0) {
        const spokenRestaurants = results.slice(0, 3).map((restaurant) => {
          const dishes = (restaurant.dishes || []).slice(0, 2).map((dish) =>
            `${dish.name}, rupees ${dish.price}`
          ).join('. ')
          return `${restaurant.name}. ${dishes}`
        }).join('. ')

        speakResponse(`${reply} ${spokenRestaurants}`)
      } else {
        speakResponse(reply)
      }
    } catch (err) {
      const messageText = err.message || 'Could not connect to Twiggy Genie.'
      setVoiceError(messageText)
      speakResponse('Sorry, something went wrong. Please try again.')
    } finally {
      setVoiceLoading(false)
    }
  }

  // Start English voice recognition (Chrome or Edge).
  const startVoiceAssistant = () => {
    if (!customerToken) {
      setAuthStep('identifier')
      setAuthError('Please log in first. After login, return here and speak to Twiggy.')
      setShowAuth(true)
      return
    }

    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition

    if (!SpeechRecognition) {
      setVoiceError('Voice recognition is not supported in this browser. Please use Google Chrome or Microsoft Edge.')
      return
    }

    if (window.speechSynthesis) window.speechSynthesis.cancel()

    const recognition = new SpeechRecognition()
    recognition.lang = 'en-IN'
    recognition.continuous = false
    recognition.interimResults = false
    recognitionRef.current = recognition

    recognition.onstart = () => {
      setIsListening(true)
      setVoiceError('')
      setVoiceTranscript('')
      setVoiceReply('')
      setVoiceResults([])
    }

    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || ''
      setVoiceTranscript(transcript)
      handleVoiceRequest(transcript)
    }

    recognition.onerror = (event) => {
      setIsListening(false)
      setVoiceError(`Microphone error: ${event.error}. Please check microphone permission and try again.`)
    }

    recognition.onend = () => setIsListening(false)

    try {
      recognition.start()
    } catch (err) {
      setIsListening(false)
      setVoiceError('The microphone could not start. Please try again.')
    }
  }

  useEffect(() => {
    return () => {
      if (recognitionRef.current) recognitionRef.current.stop()
      if ('speechSynthesis' in window) window.speechSynthesis.cancel()
    }
  }, [])

  useEffect(() => {
    const fetchRestaurants = async () => {
      try {
        const response = await fetch(`${API}/api/restaurants`)
        const data = await readResponse(response)
        setRestaurants(data.restaurants || [])
      } catch {
        setError('Could not connect to the server. Please check your backend.')
      } finally {
        setLoading(false)
      }
    }

    fetchRestaurants()
  }, [])

  const openMenu = async (restaurant) => {
    setSelectedRestaurant(restaurant)
    setMenu([])
    setMenuError('')
    setMenuLoading(true)

    try {
      const response = await fetch(
        `${API}/api/restaurants/${restaurant.id}/menu`
      )
      const data = await readResponse(response)
      setMenu(data.menu || [])
    } catch (err) {
      setMenuError(err.message || 'Could not load the menu.')
    } finally {
      setMenuLoading(false)
    }
  }

  const closeMenu = () => {
    setSelectedRestaurant(null)
    setMenu([])
    setMenuError('')
  }

  const createCart = async (token) => {
    const response = await fetch(`${API}/api/carts`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`
      }
    })

    const data = await readResponse(response)

    if (!data.cart_id) {
      throw new Error('Cart ID was not returned by the server.')
    }

    setCartId(data.cart_id)
    return data.cart_id
  }

  const fetchCart = async (id, token) => {
    const response = await fetch(`${API}/api/carts/${id}`, {
      headers: {
        Authorization: `Bearer ${token}`
      }
    })

    const data = await readResponse(response)
    const items = data.items || data.cart?.items || []

    setCartItems(items)
    return data
  }

  const addDishToCart = async (dish, quantity, token, id) => {
    const response = await fetch(`${API}/api/carts/${id}/items`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`
      },
      body: JSON.stringify({
        dish_id: dish.id,
        quantity
      })
    })

    await readResponse(response)
    await fetchCart(id, token)

    alert(`${dish.name} added to your cart! 🛒`)
  }

  // Request OTP
  const requestOtp = async (e) => {
    e.preventDefault()
    setAuthLoading(true)
    setAuthError('')
    setDemoOtp('')
    setOtp('')

    try {
      const response = await fetch(`${API}/api/customers/request-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier: identifier.trim() })
      })

      const data = await readResponse(response)
      setDemoOtp(data.demo_otp ? String(data.demo_otp) : '')
      setAuthStep('otp')
    } catch (err) {
      setAuthError(err.message || 'Could not send OTP.')
    } finally {
      setAuthLoading(false)
    }
  }

  // Verify OTP
  const verifyOtp = async (e) => {
    e.preventDefault()
    setAuthLoading(true)
    setAuthError('')

    try {
      const response = await fetch(`${API}/api/customers/verify-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          identifier: identifier.trim(),
          otp: otp.trim(),
          name: authForm.name || 'Twiggy User',
          city: authForm.city || 'Bengaluru',
          diet: selectedDiet
        })
      })

      const data = await readResponse(response)

      if (!data.access_token) {
        throw new Error('No access token received.')
      }

      const token = data.access_token

      setCustomerToken(token)
      setCustomer({
        id: data.customer_id,
        name: data.name || authForm.name || 'Foodie',
        email: identifier,
        diet: data.diet || selectedDiet
      })

      const id = await createCart(token)

      setShowAuth(false)
      setAuthStep('identifier')
      setOtp('')
      setDemoOtp('')
      setAuthError('')

      if (pendingDish) {
        await addDishToCart(
          pendingDish.dish,
          pendingDish.quantity,
          token,
          id
        )
        setPendingDish(null)
      }
    } catch (err) {
      setAuthError(err.message || 'OTP verification failed.')
    } finally {
      setAuthLoading(false)
    }
  }

  const handleAddToCart = async (dish) => {
    const quantity = selectedQuantities[dish.id] || 1

    if (!customerToken) {
      setPendingDish({ dish, quantity })
      setAuthStep('identifier')
      setAuthError('')
      setShowAuth(true)
      return
    }

    setCartLoading(true)
    setCartError('')

    try {
      let id = cartId

      if (!id) {
        id = await createCart(customerToken)
      }

      await addDishToCart(dish, quantity, customerToken, id)
    } catch (err) {
      setCartError(err.message || 'Could not add this dish to your cart.')
      alert(err.message || 'Could not add this dish to your cart.')
    } finally {
      setCartLoading(false)
    }
  }

  const openCart = async () => {
    if (!customerToken) {
      setAuthStep('identifier')
      setAuthError('')
      setShowAuth(true)
      return
    }

    setShowCart(true)
    setCartError('')

    try {
      if (cartId) {
        await fetchCart(cartId, customerToken)
      }
    } catch (err) {
      setCartError(err.message || 'Could not load your cart.')
    }
  }

  // Step 1: Create order preview
  const handleCheckout = () => {
    setCheckoutError('')
    setOrderPreview(null)
    setShowCart(false)
    setShowCheckout(true)
  }

  const createOrderPreview = async (e) => {
    e.preventDefault()
    setCheckoutLoading(true)
    setCheckoutError('')

    try {
      if (!cartId || !customerToken) {
        throw new Error('Please log in and add items to your cart.')
      }

      if (deliveryAddress.trim().length < 10) {
        throw new Error('Please enter a complete delivery address.')
      }

      const response = await fetch(`${API}/api/orders/preview`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders()
        },
        body: JSON.stringify({
          cart_id: cartId,
          delivery_address: deliveryAddress.trim()
        })
      })

      const data = await readResponse(response)
      setOrderPreview(data)
    } catch (err) {
      setCheckoutError(err.message || 'Could not create order preview.')
    } finally {
      setCheckoutLoading(false)
    }
  }

  // Step 2: Confirm and place order
  const confirmOrder = async () => {
    if (!orderPreview?.confirmation_id) return

    setCheckoutLoading(true)
    setCheckoutError('')

    try {
      const response = await fetch(`${API}/api/orders/place`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...authHeaders()
        },
        body: JSON.stringify({
          confirmation_id: orderPreview.confirmation_id
        })
      })

      const data = await readResponse(response)

      setOrderConfirmation(data)
      setOrderPreview(null)
      setShowCheckout(false)
      setOrderMessage('Your order has been placed successfully! 🎉')

      // The backend clears cart items after placing the order.
      setCartItems([])
      setTrackedOrder(null)
    } catch (err) {
      setCheckoutError(err.message || 'Could not place your order.')
    } finally {
      setCheckoutLoading(false)
    }
  }

  // Step 3: Track order
  const trackOrder = async (orderId) => {
    setCheckoutLoading(true)
    setCheckoutError('')
    setOrderMessage('')

    try {
      const response = await fetch(`${API}/api/orders/${orderId}`, {
        headers: authHeaders()
      })

      const data = await readResponse(response)
      setTrackedOrder(data)
      setOrderConfirmation(null)
    } catch (err) {
      setCheckoutError(err.message || 'Could not track this order.')
    } finally {
      setCheckoutLoading(false)
    }
  }

  // Demo: advance order status
  const simulateStatus = async () => {
    if (!trackedOrder?.order_id) return

    setCheckoutLoading(true)
    setCheckoutError('')

    try {
      const response = await fetch(
        `${API}/api/orders/${trackedOrder.order_id}/simulate-status`,
        {
          method: 'POST',
          headers: authHeaders()
        }
      )

      const data = await readResponse(response)
      setOrderMessage(data.message || 'Order status updated.')
      await trackOrder(trackedOrder.order_id)
    } catch (err) {
      setCheckoutError(err.message || 'Could not update order status.')
    } finally {
      setCheckoutLoading(false)
    }
  }

  const filteredRestaurants = restaurants.filter((restaurant) => {
    const matchesSearch =
      restaurant.name.toLowerCase().includes(search.toLowerCase()) ||
      restaurant.cuisine.toLowerCase().includes(search.toLowerCase()) ||
      restaurant.city.toLowerCase().includes(search.toLowerCase())

    const matchesCategory =
      category === 'All' || restaurant.cuisine === category

    return matchesSearch && matchesCategory
  })

  const cartCount = cartItems.reduce(
    (total, item) => total + Number(item.quantity || 0),
    0
  )

  const cartTotal = cartItems.reduce(
    (total, item) => total + Number(item.item_total || 0),
    0
  )

  return (
    <div className="app">
      <nav className="navbar">
        <div className="brand">
          🍃 Twiggy <span>Genie</span>
        </div>

        <div className="nav-links">
          <a href="#home">Home</a>
          <a href="#restaurants">Restaurants</a>
          <a href="#about">About</a>
        </div>

        {customerToken ? (
          <div className="nav-account">
            <span className="nav-welcome">Hi, {customer?.name || 'Foodie'}!</span>
            <button
              type="button"
              className="cart-button"
              onClick={() => {
                setCustomerToken('')
                setCustomer(null)
                setCartId('')
                setCartItems([])
                setVoiceReply('')
                setVoiceResults([])
                setOrderPreview(null)
                setOrderConfirmation(null)
                setTrackedOrder(null)
              }}
            >
              Log out
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="cart-button"
            onClick={() => {
              setAuthStep('identifier')
              setAuthError('')
              setShowAuth(true)
            }}
          >
            Login / Sign up
          </button>
        )}

        <button className="cart-button" onClick={openCart}>
          🛒 Cart ({cartCount})
        </button>
      </nav>

      <main>
        <section className="hero" id="home">
          <div className="hero-content">
            <p className="eyebrow">YOUR FOOD, YOUR WAY ✨</p>
            <h1>
              Good food.<br />
              <span>Good mood.</span>
            </h1>
            <p className="hero-description">
              Discover delicious food from your favourite restaurants
              and let Twiggy Genie make ordering effortless.
            </p>
            <a href="#restaurants" className="primary-button">
              Explore restaurants →
            </a>
          </div>

          <div className="hero-art">
            <div className="food-circle">🍜</div>
            <span className="floating-food food-one">🍕</span>
            <span className="floating-food food-two">🥗</span>
            <span className="floating-food food-three">🍔</span>
          </div>
        </section>

        {/* Twiggy Genie Voice Assistant */}
        <section className="voice-assistant">
          <p className="eyebrow">YOUR AI FOOD COMPANION</p>
          <h2>Talk to Twiggy Genie 🎙️</h2>
          <p className="voice-description">
            Tell me what you are craving. I'll find restaurants and dishes for you.
          </p>

          <button
            type="button"
            className={`voice-button ${isListening ? 'listening' : ''}`}
            onClick={startVoiceAssistant}
            disabled={isListening || voiceLoading}
          >
            {isListening ? '🎙️ Listening...' : voiceLoading ? '✨ Finding food...' : '🎤 Speak to Twiggy'}
          </button>

          <p className="voice-hint">
            Try saying: "I want Mysore Masala Dosa in Bengaluru"
          </p>

          {voiceTranscript && (
            <div className="voice-transcript">
              <strong>You said:</strong>
              <p>{voiceTranscript}</p>
            </div>
          )}

          {voiceLoading && <p className="voice-status">✨ Finding delicious food for you...</p>}
          {voiceError && <p className="form-error">{voiceError}</p>}

          {voiceReply && (
            <div className="voice-reply">
              <h3>🧞 Twiggy Genie says</h3>
              <p>{voiceReply}</p>
              <button
                type="button"
                className="voice-repeat"
                onClick={() => speakResponse(voiceReply)}
              >
                🔊 Hear response again
              </button>
            </div>
          )}

          {voiceResults.length > 0 && (
            <div className="voice-results">
              <h3>Restaurants I found for you</h3>
              {voiceResults.map((restaurant) => (
                <div className="voice-restaurant" key={restaurant.id}>
                  <h4>{restaurant.name}</h4>
                  <p>{restaurant.cuisine} • {restaurant.city} • ⭐ {restaurant.rating}</p>

                  {(restaurant.dishes || []).map((dish) => (
                    <div className="voice-dish" key={dish.id}>
                      <div>
                        <strong>{dish.name}</strong>
                        <p>₹{dish.price} • ⭐ {dish.rating}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleAddToCart(dish)}
                        disabled={cartLoading}
                      >
                        Add to cart
                      </button>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="search-section">
          <h2>What are you craving today?</h2>
          <p>Find your next favourite meal.</p>

          <div className="search-box">
            <span>🔍</span>
            <input
              type="text"
              placeholder="Search restaurants, cuisines or cities..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </section>

        <section className="categories">
          <h2>Explore categories</h2>
          <div className="category-list">
            {categories.map((item) => (
              <button
                key={item}
                className={category === item ? 'category active' : 'category'}
                onClick={() => setCategory(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </section>

        <section className="restaurants" id="restaurants">
          <div className="section-heading">
            <div>
              <h2>Popular restaurants</h2>
              <p>Discover delicious places from our restaurant collection.</p>
            </div>
            <span>{filteredRestaurants.length} restaurants</span>
          </div>

          {loading && <p>Loading restaurants... 🍽️</p>}
          {error && <p>{error}</p>}

          {!loading && !error && (
            <div className="restaurant-grid">
              {filteredRestaurants.map((restaurant) => (
                <article className="restaurant-card" key={restaurant.id}>
                  <div className="restaurant-image">
                    <span>{getFoodEmoji(restaurant.cuisine)}</span>
                    <small>{restaurant.is_open ? 'OPEN' : 'CLOSED'}</small>
                  </div>

                  <div className="restaurant-info">
                    <h3>{restaurant.name}</h3>
                    <p>{restaurant.cuisine} • {restaurant.city}</p>

                    <div className="restaurant-meta">
                      <span>⭐ {restaurant.rating}</span>
                      <span>
                        {restaurant.is_open ? '🟢 Open now' : '🔴 Closed'}
                      </span>
                    </div>

                    <div className="card-bottom">
                      <span>{restaurant.id}</span>
                      <button
                        disabled={!restaurant.is_open}
                        onClick={() => openMenu(restaurant)}
                      >
                        View menu →
                      </button>
                    </div>
                  </div>
                </article>
              ))}

              {filteredRestaurants.length === 0 && (
                <p>No restaurants found. Try another search.</p>
              )}
            </div>
          )}
        </section>

        <section className="genie-banner" id="about">
          <div>
            <p>MEET YOUR FOOD ASSISTANT</p>
            <h2>Your personal food genie is here! ✨</h2>
            <span>
              Discover, choose and order your favourite food with Twiggy Genie.
            </span>
          </div>
          <div className="genie-emoji">🧞‍♂️</div>
        </section>
      </main>

      <footer>
        <div className="brand">
          🍃 Twiggy <span>Genie</span>
        </div>
        <p>Made with ❤️ for food lovers.</p>
        <p>© 2026 Twiggy Genie</p>
      </footer>

      {/* Restaurant menu */}
      {selectedRestaurant && (
        <div className="menu-overlay" onClick={closeMenu}>
          <div className="menu-modal" onClick={(e) => e.stopPropagation()}>
            <button className="menu-close" onClick={closeMenu}>✕</button>

            <p className="eyebrow">EXPLORE THE MENU</p>
            <h2>{selectedRestaurant.name}</h2>
            <p className="menu-subtitle">
              {selectedRestaurant.cuisine} • {selectedRestaurant.city}
            </p>

            {menuLoading && <p>Loading delicious dishes... 🍽️</p>}
            {menuError && <p>{menuError}</p>}

            {!menuLoading && !menuError && (
              <>
                <p className="menu-count">{menu.length} dishes available</p>

                <div className="menu-list">
                  {menu.map((dish) => (
                    <div className="menu-item" key={dish.id}>
                      <div>
                        <h3>{dish.name}</h3>
                        <p>{dish.veg_type} • {dish.spice_level} spice</p>
                        <p>
                          {dish.jain_friendly ? '🌿 Jain friendly' : ''}
                          {dish.allergens ? ` • Allergens: ${dish.allergens}` : ''}
                        </p>
                        <small>⏱️ {dish.prep_minutes} minutes</small>
                      </div>

                      <div className="menu-price">
                        <strong>₹{dish.price}</strong>
                        <span>⭐ {dish.rating}</span>

                        <div className="dish-quantity">
                          <button
                            onClick={() =>
                              setSelectedQuantities((old) => ({
                                ...old,
                                [dish.id]: Math.max(1, (old[dish.id] || 1) - 1)
                              }))
                            }
                          >
                            −
                          </button>

                          <span>{selectedQuantities[dish.id] || 1}</span>

                          <button
                            onClick={() =>
                              setSelectedQuantities((old) => ({
                                ...old,
                                [dish.id]: (old[dish.id] || 1) + 1
                              }))
                            }
                          >
                            +
                          </button>
                        </div>

                        <button
                          className="add-cart-button"
                          disabled={cartLoading}
                          onClick={() => handleAddToCart(dish)}
                        >
                          Add to Cart
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}

            {cartError && <p className="form-error">{cartError}</p>}

            <button className="menu-back-button" onClick={closeMenu}>
              Back to restaurants
            </button>
          </div>
        </div>
      )}

      {/* OTP login */}
      {showAuth && (
        <div className="menu-overlay" onClick={() => setShowAuth(false)}>
          <div className="auth-modal" onClick={(e) => e.stopPropagation()}>
            <button className="menu-close" onClick={() => setShowAuth(false)}>
              ✕
            </button>

            <p className="eyebrow">WELCOME TO TWIGGY GENIE ✨</p>

            <h2>
              {authStep === 'identifier'
                ? 'Welcome to Twiggy Genie!'
                : 'Verify your OTP'}
            </h2>

            <p className="menu-subtitle">
              {authStep === 'identifier'
                ? 'Enter your email or mobile number to continue.'
                : `We generated an OTP for ${identifier}.`}
            </p>

            {authStep === 'otp' && (
              <div
                style={{
                  background: '#eaf8ef',
                  border: '1px solid #a8dfba',
                  borderRadius: '12px',
                  padding: '16px',
                  margin: '16px 0',
                  textAlign: 'center'
                }}
              >
                <p style={{ color: '#216b3b', fontWeight: 600, margin: '4px 0' }}>
                  🔐 Demo OTP
                </p>
                {demoOtp ? (
                  <>
                    <h2 style={{ color: '#176b36', fontSize: '30px', letterSpacing: '8px', margin: '12px 0' }}>
                      {demoOtp}
                    </h2>
                    <small style={{ color: '#376b48' }}>
                      Enter this code below to verify and continue.
                    </small>
                  </>
                ) : (
                  <p style={{ color: '#8a4b08', margin: '8px 0' }}>
                    Demo OTP was not included in the server response. Check that your backend returns the <code>demo_otp</code> field.
                  </p>
                )}
                <p style={{ color: '#376b48', fontSize: '12px', margin: '10px 0 0' }}>
                  Demo mode: no SMS or email is sent.
                </p>
              </div>
            )}

            <form
              className="auth-form"
              onSubmit={authStep === 'identifier' ? requestOtp : verifyOtp}
            >
              {authStep === 'identifier' ? (
                <>
                  <input
                    type="text"
                    placeholder="Email address or mobile number"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    required
                  />

                  <input
                    placeholder="Your name (optional)"
                    value={authForm.name}
                    onChange={(e) =>
                      setAuthForm({ ...authForm, name: e.target.value })
                    }
                  />

                  <input
                    placeholder="City"
                    value={authForm.city}
                    onChange={(e) =>
                      setAuthForm({ ...authForm, city: e.target.value })
                    }
                  />
                </>
              ) : (
                <>
                  <fieldset style={{ border: 0, padding: 0, margin: '0 0 14px', textAlign: 'left' }}>
                    <legend style={{ fontWeight: 600, marginBottom: '10px', color: '#222' }}>
                      Food preference
                    </legend>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                      {[
                        { value: 'veg', label: 'Vegetarian' },
                        { value: 'eggetarian', label: 'Eggetarian (includes egg)' },
                        { value: 'nonveg', label: 'Non-vegetarian' },
                        { value: 'jain', label: 'Jain' }
                      ].map((option) => (
                        <label
                          key={option.value}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '8px',
                            minHeight: '48px',
                            padding: '10px',
                            border: selectedDiet === option.value ? '2px solid #7545a5' : '1px solid #d8d8d8',
                            borderRadius: '10px',
                            background: selectedDiet === option.value ? '#f5effb' : '#fff',
                            color: '#222',
                            cursor: 'pointer',
                            fontSize: '14px'
                          }}
                        >
                          <input
                            type="radio"
                            name="foodPreference"
                            value={option.value}
                            checked={selectedDiet === option.value}
                            onChange={() => setSelectedDiet(option.value)}
                            required
                            style={{ accentColor: '#7545a5' }}
                          />
                          <span>{option.label}</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <input
                    type="text"
                    placeholder="Enter 6-digit OTP"
                  value={otp}
                  onChange={(e) =>
                    setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))
                  }
                  maxLength={6}
                  required
                  />
                </>
              )}

              {authError && <p className="form-error">{authError}</p>}

              <button className="auth-submit" type="submit" disabled={authLoading}>
                {authLoading
                  ? 'Please wait...'
                  : authStep === 'identifier'
                    ? 'Send OTP'
                    : 'Verify & Login'}
              </button>
            </form>

            {authStep === 'otp' && (
              <p className="auth-switch">
                Didn't receive an OTP?
                <button
                  onClick={() => {
                    setOtp('')
                    setAuthError('')
                    setAuthStep('identifier')
                  }}
                >
                  Try again
                </button>
              </p>
            )}
          </div>
        </div>
      )}

      {/* Cart */}
      {showCart && (
        <div className="menu-overlay" onClick={() => setShowCart(false)}>
          <div className="cart-modal" onClick={(e) => e.stopPropagation()}>
            <button className="menu-close" onClick={() => setShowCart(false)}>
              ✕
            </button>

            <p className="eyebrow">YOUR ORDER</p>
            <h2>My Cart 🛒</h2>

            {cartError && <p className="form-error">{cartError}</p>}

            {cartItems.length === 0 ? (
              <p>Your cart is empty. Explore restaurants and add your favourite dishes!</p>
            ) : (
              <>
                <div className="cart-items">
                  {cartItems.map((item, index) => (
                    <div className="cart-row" key={item.dish_id || item.id || index}>
                      <div>
                        <h3>{item.dish_name || item.name || item.dish_id}</h3>
                        <p>Quantity: {item.quantity}</p>
                      </div>
                      <strong>₹{Number(item.item_total || 0)}</strong>
                    </div>
                  ))}
                </div>

                <div className="cart-total">
                  <strong>Total</strong>
                  <strong>₹{cartTotal}</strong>
                </div>

                <button
                  className="auth-submit"
                  onClick={handleCheckout}
                >
                  Proceed to Checkout →
                </button>
              </>
            )}

            <button
              className="menu-back-button"
              onClick={() => setShowCart(false)}
            >
              Continue browsing
            </button>
          </div>
        </div>
      )}

      {/* Checkout and order preview */}
      {showCheckout && (
        <div className="menu-overlay" onClick={() => setShowCheckout(false)}>
          <div className="cart-modal checkout-modal" onClick={(e) => e.stopPropagation()}>
            <button
              className="menu-close"
              onClick={() => setShowCheckout(false)}
            >
              ✕
            </button>

            <p className="eyebrow">ALMOST THERE ✨</p>
            <h2>Checkout</h2>

            {!orderPreview ? (
              <>
                <h3>Delivery address</h3>
                <form className="auth-form" onSubmit={createOrderPreview}>
                  <textarea
                    rows={4}
                    placeholder="Enter your complete delivery address, including house number, street, area and city..."
                    value={deliveryAddress}
                    onChange={(e) => setDeliveryAddress(e.target.value)}
                    required
                    minLength={10}
                  />

                  <div className="cart-total">
                    <strong>Order total</strong>
                    <strong>₹{cartTotal}</strong>
                  </div>

                  {checkoutError && (
                    <p className="form-error">{checkoutError}</p>
                  )}

                  <button
                    className="auth-submit"
                    type="submit"
                    disabled={checkoutLoading}
                  >
                    {checkoutLoading ? 'Preparing order...' : 'Review Order →'}
                  </button>
                </form>
              </>
            ) : (
              <>
                <h3>Review your order</h3>
                <p><strong>Delivery address:</strong></p>
                <p>{orderPreview.delivery_address}</p>

                <div className="cart-items">
                  {orderPreview.items.map((item) => (
                    <div className="cart-row" key={item.dish_id}>
                      <div>
                        <h3>{item.dish_name}</h3>
                        <p>Quantity: {item.quantity}</p>
                      </div>
                      <strong>₹{item.item_total}</strong>
                    </div>
                  ))}
                </div>

                <div className="cart-total">
                  <strong>Total payable</strong>
                  <strong>₹{orderPreview.total_price}</strong>
                </div>

                <p className="menu-subtitle">
                  Please confirm your order within 10 minutes.
                </p>

                {checkoutError && (
                  <p className="form-error">{checkoutError}</p>
                )}

                <button
                  className="auth-submit"
                  onClick={confirmOrder}
                  disabled={checkoutLoading}
                >
                  {checkoutLoading ? 'Placing order...' : 'Confirm & Place Order'}
                </button>

                <button
                  className="menu-back-button"
                  onClick={() => setOrderPreview(null)}
                >
                  Change address
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {/* Order confirmation */}
      {orderConfirmation && (
        <div className="menu-overlay">
          <div className="cart-modal checkout-modal">
            <p className="eyebrow">ORDER SUCCESSFUL 🎉</p>
            <h2>Your order is placed!</h2>
            <p>{orderMessage}</p>

            <div className="order-success">
              <h3>Order ID</h3>
              <p className="order-id">{orderConfirmation.order_id}</p>

              <p><strong>Status:</strong> {orderConfirmation.status}</p>
              <p><strong>Total:</strong> ₹{orderConfirmation.total_price}</p>
              <p><strong>Delivery address:</strong></p>
              <p>{orderConfirmation.delivery_address}</p>
            </div>

            {checkoutError && <p className="form-error">{checkoutError}</p>}

            <button
              className="auth-submit"
              onClick={() => trackOrder(orderConfirmation.order_id)}
              disabled={checkoutLoading}
            >
              Track My Order →
            </button>

            <button
              className="menu-back-button"
              onClick={() => setOrderConfirmation(null)}
            >
              Continue browsing
            </button>
          </div>
        </div>
      )}

      {/* Order tracking */}
      {trackedOrder && (
        <div className="menu-overlay">
          <div className="cart-modal checkout-modal">
            <button
              className="menu-close"
              onClick={() => setTrackedOrder(null)}
            >
              ✕
            </button>

            <p className="eyebrow">ORDER TRACKING</p>
            <h2>Track your order 📦</h2>

            <p><strong>Order ID:</strong></p>
            <p className="order-id">{trackedOrder.order_id}</p>

            <div className="order-success">
              <h3>Current status</h3>
              <h2>{trackedOrder.status}</h2>
              <p>Total: ₹{trackedOrder.total_price}</p>
              <p>Delivery address: {trackedOrder.delivery_address}</p>
            </div>

            <p className="menu-subtitle">
              This is a demo status tracker. Use the button to simulate the next status.
            </p>

            {orderMessage && <p>{orderMessage}</p>}
            {checkoutError && <p className="form-error">{checkoutError}</p>}

            <button
              className="auth-submit"
              onClick={simulateStatus}
              disabled={
                checkoutLoading ||
                ['DELIVERED', 'CANCELLED'].includes(trackedOrder.status)
              }
            >
              {checkoutLoading ? 'Updating...' : 'Simulate Next Status'}
            </button>

            <button
              className="menu-back-button"
              onClick={() => setTrackedOrder(null)}
            >
              Close tracking
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default App
