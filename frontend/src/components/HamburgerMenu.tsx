import React from 'react';
import { 
  X, Home, History, BookOpen, Bookmark, 
  Settings, HelpCircle, Info, LogOut, MessageSquare, Sparkles,
  User, Video, ChevronRight, LogIn
} from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import signxLogo from '../assets/signx_logo.png';

interface HamburgerMenuProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenAssistant: () => void;
}

export default function HamburgerMenu({ isOpen, onClose, onOpenAssistant }: HamburgerMenuProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout, isAuthenticated } = useAuth();

  if (!isOpen) return null;

  const navLinks = [
    { label: 'Home', icon: Home, path: '/translator' },
    { 
      label: 'Sign Avatar', 
      icon: Sparkles, 
      path: '/sign-avatar',
      badge: 'Speech → Sign'
    },
    { label: 'Profile', icon: User, path: '/profile' },
    { 
      label: 'Learn From Here', 
      icon: Video, 
      path: '/learn-from-here',
      badge: 'Training Videos'
    },
    { label: 'Learn Sign Language', icon: BookOpen, path: '/learn' },
    { label: 'Saved Translations', icon: Bookmark, path: '/history' },
    { label: 'History', icon: History, path: '/history' },
    { label: 'Settings', icon: Settings, path: '/settings' },
  ];

  return (
    <div className="fixed inset-0 z-50 overflow-hidden">
      {/* Backdrop */}
      <div 
        className="absolute inset-0 bg-charcoal-900/40 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      {/* Drawer Panel */}
      <div className="absolute inset-y-0 left-0 max-w-xs w-full bg-cream-100 shadow-2xl flex flex-col justify-between z-10 border-r border-cream-300">
        
        {/* Top Header & Official Logo */}
        <div className="p-5 border-b border-cream-200 space-y-4">
          <div className="flex items-center justify-between">
            <button
              onClick={onClose}
              aria-label="Close menu"
              className="w-10 h-10 rounded-2xl bg-white border border-cream-300 flex items-center justify-center text-charcoal-700 hover:text-coral-500 hover:border-coral-300 transition-all shadow-sm"
            >
              <X className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-2">
              <img 
                src={signxLogo} 
                alt="SignX Logo" 
                className="w-8 h-8 object-contain rounded-lg shadow-sm"
              />
              <div className="flex items-center">
                <span className="text-xl font-extrabold text-charcoal-900 font-display">Sign</span>
                <span className="text-2xl font-black bg-gradient-to-br from-coral-500 to-forest-700 bg-clip-text text-transparent font-display">
                  X
                </span>
              </div>
            </div>
          </div>

          {/* User Profile Quick Card in Hamburger Menu */}
          {user ? (
            <Link
              to="/profile"
              onClick={onClose}
              className="p-3 rounded-2xl bg-white border border-cream-300 hover:border-coral-300 transition-all shadow-sm flex items-center gap-3 group"
            >
              {user.photoURL ? (
                <img
                  src={user.photoURL}
                  alt={user.name || 'User'}
                  className="w-10 h-10 rounded-xl object-cover border border-coral-200"
                  referrerPolicy="no-referrer"
                />
              ) : (
                <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-coral-500 to-forest-700 flex items-center justify-center text-white font-bold text-sm font-display shadow-sm">
                  {user.name ? user.name.charAt(0).toUpperCase() : 'U'}
                </div>
              )}
              <div className="flex-1 min-w-0">
                <h4 className="text-xs font-bold text-charcoal-900 truncate group-hover:text-coral-600 transition-colors">
                  {user.name || 'Communicator'}
                </h4>
                <p className="text-[11px] text-charcoal-500 truncate font-mono">
                  {user.email || 'user@signx.in'}
                </p>
              </div>
              <ChevronRight className="w-4 h-4 text-charcoal-400 group-hover:text-coral-500 transition-colors" />
            </Link>
          ) : (
            <Link
              to="/login"
              onClick={onClose}
              className="p-3 rounded-2xl bg-white border border-cream-300 hover:border-coral-300 transition-all shadow-sm flex items-center gap-2.5 text-xs font-bold text-coral-600"
            >
              <LogIn className="w-4 h-4" />
              <span>Sign In / Create Account</span>
            </Link>
          )}
        </div>

        {/* Navigation Items */}
        <div className="flex-1 py-4 px-3 overflow-y-auto space-y-1">
          {navLinks.map((item) => {
            const Icon = item.icon;
            const isActive = location.pathname === item.path;

            return (
              <Link
                key={item.label}
                to={item.path}
                onClick={onClose}
                className={`flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-xs sm:text-sm font-semibold transition-all ${
                  isActive
                    ? 'bg-white text-coral-600 shadow-sm border border-coral-200 font-bold'
                    : 'text-charcoal-700 hover:bg-white/80 hover:text-charcoal-900'
                }`}
              >
                <div className="flex items-center gap-3">
                  <Icon className={`w-4 h-4 ${isActive ? 'text-coral-500' : 'text-charcoal-500'}`} />
                  <span>{item.label}</span>
                </div>
                {item.badge && (
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-coral-100 text-coral-600 border border-coral-200">
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}

          {/* Help & Support -> Opens SignX Assistant */}
          <button
            onClick={() => {
              onClose();
              onOpenAssistant();
            }}
            className="w-full flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-xs sm:text-sm font-semibold text-charcoal-700 hover:bg-white/80 hover:text-charcoal-900 transition-all text-left"
          >
            <HelpCircle className="w-4 h-4 text-charcoal-500" />
            <span>Help & Support</span>
          </button>

          {/* About */}
          <Link
            to="/about"
            onClick={onClose}
            className={`flex items-center gap-3 px-3.5 py-2.5 rounded-2xl text-xs sm:text-sm font-semibold transition-all ${
              location.pathname === '/about'
                ? 'bg-white text-coral-600 shadow-sm border border-coral-200 font-bold'
                : 'text-charcoal-700 hover:bg-white/80 hover:text-charcoal-900'
            }`}
          >
            <Info className="w-4 h-4 text-charcoal-500" />
            <span>About</span>
          </Link>
        </div>

        {/* Assistant Promo Card & Logout */}
        <div className="p-4 border-t border-cream-200 space-y-2.5">
          {/* SignX Assistant Action Card */}
          <div 
            onClick={() => {
              onClose();
              onOpenAssistant();
            }}
            className="p-3 rounded-2xl bg-gradient-to-br from-coral-50 to-forest-50 border border-coral-200/80 cursor-pointer hover:border-coral-300 transition-all shadow-sm"
          >
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 rounded-xl bg-coral-500 text-white flex items-center justify-center shadow-sm">
                <MessageSquare className="w-3.5 h-3.5" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1">
                  <h4 className="text-xs font-bold text-charcoal-900">SignX Assistant</h4>
                  <Sparkles className="w-3 h-3 text-coral-500" />
                </div>
                <p className="text-[10px] text-charcoal-500 truncate">Ask questions & practice ISL</p>
              </div>
            </div>
          </div>

          {/* Logout Button */}
          {isAuthenticated ? (
            <button
              onClick={() => {
                logout();
                onClose();
                navigate('/login');
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-2xl text-xs font-semibold text-rose-600 hover:bg-rose-50 transition-all text-left"
            >
              <LogOut className="w-4 h-4 text-rose-500" />
              <span>Logout</span>
            </button>
          ) : (
            <Link
              to="/login"
              onClick={onClose}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-2xl text-xs font-semibold text-coral-600 hover:bg-coral-50 transition-all"
            >
              <LogIn className="w-4 h-4 text-coral-500" />
              <span>Sign In</span>
            </Link>
          )}
        </div>

      </div>
    </div>
  );
}
