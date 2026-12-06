import React from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { formatMoney } from '@/lib/money'
import { useEquipment, usePackages } from '@/lib/queries'
import { useEquipmentCategories } from '@/lib/queries'

export default function Home() {
  const { data: equipmentData } = useEquipment({ limit: 6, offset: 0, sort: 'newest' })
  const { data: kidsPackages } = usePackages({ age_category: 'kids', limit: 4, offset: 0 })
  const { data: teenPackages } = usePackages({ age_category: 'teenagers', limit: 4, offset: 0 })
  const { data: youthPackages } = usePackages({ age_category: 'youths', limit: 4, offset: 0 })

  const featuredEquipment = equipmentData?.items || []
  const kids = kidsPackages?.items || []
  const teens = teenPackages?.items || []
  const youths = youthPackages?.items || []

  const navigate = useNavigate()

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Sticky Navbar */}
      <nav className="fixed top-0 left-0 right-0 z-50 bg-white/95 backdrop-blur-md border-b border-gray-200">
        <div className="container max-w-7xl mx-auto px-4 h-16 flex items-center justify-between">
          <Link to="/" className="text-xl font-bold text-blue-600 hover:text-blue-800">
            🎉 PartyPlay
          </Link>
          <div className="hidden md:flex items-center gap-8">
            <Link to="/equipment" className="text-gray-600 hover:text-blue-600 transition-colour font-medium">
              Equipment
            </Link>
            <Link to="/packages" className="text-gray-600 hover:text-blue-600 transition-colour font-medium">
              Packages
            </Link>
          </div>
          <div className="flex items-center gap-3">
            <a
              href="https://wa.me/+254700000000"
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-full text-sm font-medium hover:bg-green-700 transition-colour"
            >
              💬 WhatsApp
            </a>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="relative bg-gradient-to-b from-blue-600 via-purple-500 to-pink-400 min-h-[600px] overflow-hidden">
        <div className="absolute inset-0">
          {/* Decorative circles */}
          <div className="absolute rounded-full bg-white/20 opacity-30 top-20 left-20 w-96 h-96 blur-3xl animate-pulse-slow" />
          <div className="absolute rounded-full bg-yellow/20 opacity-40 bottom-20 right-20 w-64 h-64 blur-xl" />
        </div>
        <div className="relative min-h-[600px] flex items-center justify-center px-4 py-20">
          <div className="container max-w-7xl mx-auto text-center">
            <h1 className="text-5xl md:text-7xl font-extrabold tracking-wider mb-6 title-font text-white">
              Make Every <span className="text-transparent bg-clip-text bg-gradient-to-r from-orange-400 to-pink-300">Party</span> Unforgettable
            </h1>
            <p className="text-xl md:text-2xl text-white/80 mb-8 max-w-2xl mx-auto leading-relaxed">
              Quality play equipment hired for kids' parties, teen gatherings, and youth events. From bounce houses to interactive games — we've got everything you need for the best party ever.
            </p>
            <div className="flex gap-4 justify-center flex-wrap">
              <Link
                to="/equipment"
                className="px-8 py-4 bg-white text-blue-600 font-bold rounded-xl shadow-xl hover:shadow-2xl transition-all duration-300 text-lg"
              >
                Browse Equipment
              </Link>
              <Link
                to="/packages"
                className="px-8 py-4 border-2 border-white text-white font-bold rounded-xl shadow-xl hover:bg-white hover:text-blue-600 transition-all duration-300 text-lg"
              >
                View Packages
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Featured Equipment */}
      <section className="container mx-auto px-4 py-16">
        <h2 className="text-3xl font-bold text-center text-gray-800 mb-10">Featured Equipment</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {featuredEquipment.map((eq: any) => (
            <div
              key={eq.id}
              className="group bg-white rounded-2xl overflow-hidden shadow-lg hover:shadow-2xl transition-shadow duration-300 cursor-pointer hover:border-blue-500"
            >
              <img
                src={eq.image_url || '/placeholder-equipment.jpg'}
                alt={eq.name}
                className="w-full h-48 object-cover transition-transform duration-500 group-hover:scale-105"
              />
              <div className="p-5">
                <h3 className="text-xl font-bold text-gray-800 mb-2">{eq.name}</h3>
                <p className="text-sm text-gray-500 mb-3 line-clamp-2">{eq.description}</p>
                <p className="text-lg font-medium text-blue-600">{formatMoney(eq.price_per_day)} / day</p>
                <Link
                  to={`/equipment/${eq.id}`}
                  className="mt-3 inline-block text-sm text-blue-600 font-medium hover:underline transition-colors"
                >
                  View details →
                </Link>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Age Tier Packages */}
      <section className="container mx-auto px-4 py-16 bg-white">
        <h2 className="text-3xl font-bold text-center text-gray-800 mb-10">Packages by Age Group</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 max-w-7xl mx-auto">

          {/* Kids */}
          {kids.length > 0 && (
            <div>
              <h3 className="text-2xl font-semibold text-green-600 mb-6 text-center">Kids</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {kids.map((pkg: any) => (
                  <div
                    key={pkg.id}
                    className="bg-gradient-to-b from-green-50 to-white border-l-4 border-green-500 rounded-lg p-4 hover:bg-green-100 transition-colors cursor-pointer"
                  >
                    <h4 className="font-semibold text-gray-800">{pkg.name}</h4>
                    <p className="text-sm text-gray-500 mt-1 line-clamp-2">{pkg.description}</p>
                    <p className="mt-2 font-medium text-green-600">{formatMoney(pkg.price)}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Teenagers */}
          {teens.length > 0 && (
            <div>
              <h3 className="text-2xl font-semibold text-blue-600 mb-6 text-center">Teenagers</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {teens.map((pkg: any) => (
                  <div
                    key={pkg.id}
                    className="bg-gradient-to-b from-blue-50 to-white border-l-4 border-blue-500 rounded-lg p-4 hover:bg-blue-100 transition-colors cursor-pointer"
                  >
                    <h4 className="font-semibold text-gray-800">{pkg.name}</h4>
                    <p className="text-sm text-gray-500 mt-1 line-clamp-2">{pkg.description}</p>
                    <p className="mt-2 font-medium text-blue-600">{formatMoney(pkg.price)}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Youths */}
          {youths.length > 0 && (
            <div>
              <h3 className="text-2xl font-semibold text-purple-600 mb-6 text-center">Youths</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {youths.map((pkg: any) => (
                  <div
                    key={pkg.id}
                    className="bg-gradient-to-b from-purple-50 to-white border-l-4 border-purple-500 rounded-lg p-4 hover:bg-purple-100 transition-colors cursor-pointer"
                  >
                    <h4 className="font-semibold text-gray-800">{pkg.name}</h4>
                    <p className="text-sm text-gray-500 mt-1 line-clamp-2">{pkg.description}</p>
                    <p className="mt-2 font-medium text-purple-600">{formatMoney(pkg.price)}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Trust badges / social proof */}
      <section className="container mx-auto px-4 py-16">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 max-w-7xl mx-auto text-center">
          <div>
            <div className="text-4xl font-bold text-blue-600 mb-2">150+</div>
            <div className="text-gray-600">Happy Kids</div>
          </div>
          <div>
            <div className="text-4xl font-bold text-green-600 mb-2">50+</div>
            <div className="text-gray-600">Equipment Items</div>
          </div>
          <div>
            <div className="text-4xl font-bold text-purple-600 mb-2">10+</div>
            <div className="text-gray-600">Party Packages</div>
          </div>
          <div>
            <div className="text-4xl font-bold text-pink-600 mb-2">5</div>
            <div className="text-gray-600">Years Experience</div>
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="relative overflow-hidden bg-gradient-to-b from-purple-600 to-pink-500 py-24">
        <div className="absolute inset-0">
          <div className="absolute inset-0 bg-white opacity-20" />
        </div>
        <div className="container mx-auto px-4 max-w-2xl text-center">
          <h2 className="text-4xl font-extrabold text-white mb-6 title-font">
            Ready for the <span className="text-transparent bg-clip-text bg-gradient-to-r from-orange-400 to-pink-300">Best Party</span>?
          </h2>
          <p className="text-white/80 text-lg mb-8 max-w-xl mx-auto">
            Browse our equipment, pick your dates, and book online in just a few clicks. No hassle, just fun!
          </p>
          <div className="flex gap-4 justify-center flex-wrap">
            <Link
              to="/equipment"
              className="px-8 py-4 bg-white text-blue-600 font-bold rounded-xl shadow-xl hover:shadow-2xl transition-all duration-300"
            >
              Browse Equipment
            </Link>
            <Link
              to="/packages"
              className="px-8 py-4 border-2 border-white text-white font-bold rounded-xl shadow-xl hover:bg-white hover:text-blue-600 transition-all duration-300"
            >
              View Packages
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-gray-800 text-gray-300 py-16">
        <div className="container mx-auto px-4">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-12 mb-12">
            <div>
              <h4 className="text-xl font-bold text-white mb-4">🎉 PartyPlay</h4>
              <p className="text-gray-400 text-sm">
                Quality equipment hire for unforgettable parties. Kids, teens, and youths — we've got you covered.
              </p>
            </div>
            <div>
              <h4 className="text-xl font-bold text-white mb-4">Company</h4>
              <ul className="space-y-3 text-gray-400 text-sm">
                <li><Link to="/about" className="hover:text-white transition-colors">About Us</Link></li>
                <li><Link to="/contact" className="hover:text-white transition-colors">Contact</Link></li>
                <li><Link to="/terms" className="hover:text-white transition-colors">Terms of Service</Link></li>
                <li><Link to="/privacy" className="hover:text-white transition-colors">Privacy Policy</Link></li>
              </ul>
            </div>
            <div>
              <h4 className="text-xl font-bold text-white mb-4">Equipment</h4>
              <ul className="space-y-3 text-gray-400 text-sm">
                <li><Link to="/equipment" className="hover:text-white transition-colors">Browse Equipment</Link></li>
                <li><Link to="/packages" className="hover:text-white transition-colors">Packages</Link></li>
              </ul>
            </div>
            <div>
              <h4 className="text-xl font-bold text-white mb-4">Support</h4>
              <ul className="space-y-3 text-gray-400 text-sm">
                <li><Link to="/faq" className="hover:text-white transition-colors">FAQ</Link></li>
                <li>
                  <a
                    href="https://wa.me/+254700000000"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-white transition-colors"
                  >
                    WhatsApp Support
                  </a>
                </li>
              </ul>
            </div>
          </div>
          <div className="pt-8 border-t border-gray-700 flex flex-col md:flex-row justify-between items-center gap-4">
            <p className="text-gray-400 text-sm copyright">2024 PartyPlay. All rights reserved.</p>
            <div className="flex gap-6">
              <a
                href="https://wa.me/+254700000000"
                target="_blank"
                rel="noopener noreferrer"
                className="text-gray-400 hover:text-green-400 transition-colors text-sm"
              >
                💬 WhatsApp
              </a>
              <a
                href="mailto:support@partyplay.co.ke"
                className="text-gray-400 hover:text-blue-400 transition-colors text-sm"
              >
                📧 Email
              </a>
            </div>
          </div>
        </div>
      </footer>
    </div>
  )
}