import React, { useState, useEffect } from 'react';
import { useAuth } from '../hooks/useAuth';
import { useNavigate, Link } from 'react-router-dom';
import { 
  ChevronLeft, User as UserIcon, Mail, Globe, Shield, 
  Sparkles, Award, Phone, FileText, CheckCircle2, 
  AlertCircle, LogOut, Save, Camera, ArrowRight 
} from 'lucide-react';
import { saveUserProfile, getUserProfile } from '../config/firebase';

const INDIAN_LANGUAGES = [
  'English (India)',
  'Hindi (हिन्दी)',
  'Marathi (मराठी)',
  'Tamil (தமிழ்)',
  'Telugu (తెలుగు)',
  'Bengali (বাংলা)',
  'Gujarati (ગુજરાતી)',
  'Kannada (ಕನ್ನಡ)',
  'Malayalam (മലയാളം)',
  'Punjabi (ਪੰਜਾਬੀ)',
];

const COMMUNICATOR_ROLES = [
  'ISL Communicator',
  'Learner / Student',
  'Deaf / Hard of Hearing',
  'Hearing Ally / Family',
  'Educator / Interpreter',
  'Healthcare / Service Provider',
  'General Explorer',
];

export default function Profile() {
  const { user, updateUser, logout } = useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState(user?.name || '');
  const [email] = useState(user?.email || '');
  const [preferredLanguage, setPreferredLanguage] = useState(user?.preferredLanguage || 'English (India)');
  const [role, setRole] = useState(user?.role || 'ISL Communicator');
  const [phone, setPhone] = useState(user?.phone || '');
  const [bio, setBio] = useState(user?.bio || '');
  
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState('');
  const [saveError, setSaveError] = useState('');

  // Fetch Firestore profile data on mount if available to keep in sync
  useEffect(() => {
    if (user?.id) {
      getUserProfile(user.id).then((profile) => {
        if (profile) {
          if (profile.name) setName(profile.name);
          if (profile.preferredLanguage) setPreferredLanguage(profile.preferredLanguage);
          if (profile.role) setRole(profile.role);
          if (profile.phone) setPhone(profile.phone);
          if (profile.bio) setBio(profile.bio);
        }
      }).catch(console.warn);
    }
  }, [user?.id]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setSaveSuccess('');
    setSaveError('');

    try {
      const updatedData = {
        name: name.trim() || user?.name || 'SignX User',
        preferredLanguage,
        role,
        phone: phone.trim(),
        bio: bio.trim(),
      };

      // Save to Cloud Firestore
      if (user?.id) {
        await saveUserProfile({ uid: user.id, email: user.email, displayName: updatedData.name, photoURL: user.photoURL }, updatedData);
      }

      // Update AuthContext state + localStorage
      updateUser(updatedData);

      setSaveSuccess('Profile information saved successfully!');
      setTimeout(() => setSaveSuccess(''), 4000);
    } catch (err: any) {
      setSaveError('Failed to save profile. Please try again.');
    } finally {
      setIsSaving(false);
    }
  };

  const isGoogleAccount = user?.id?.startsWith('firebase-google') || !!user?.photoURL;

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-charcoal-900 font-sans pb-16 selection:bg-coral-200">
      
      {/* Top Navigation Header */}
      <header className="sticky top-0 z-40 bg-[#FAF7F2]/90 backdrop-blur-md border-b border-cream-300 px-4 py-3 sm:px-6">
        <div className="max-w-4xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => navigate('/translator')}
              aria-label="Back to home"
              className="w-10 h-10 rounded-2xl bg-white border border-cream-300 flex items-center justify-center text-charcoal-700 hover:text-coral-500 hover:border-coral-300 transition-all shadow-sm active:scale-95"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
            <h1 className="text-lg sm:text-xl font-extrabold text-charcoal-900 font-display">
              My Profile
            </h1>
          </div>

          <div className="flex items-center gap-2">
            <Link
              to="/learn-from-here"
              className="hidden sm:flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-cream-200 hover:bg-cream-300 text-charcoal-800 text-xs font-bold transition-all"
            >
              <span>Learn From Here</span>
              <ArrowRight className="w-3.5 h-3.5 text-coral-500" />
            </Link>
            <button
              onClick={() => {
                logout();
                navigate('/login');
              }}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-rose-600 hover:bg-rose-50 text-xs font-bold transition-all border border-rose-200"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Log Out</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Profile Form */}
      <main className="max-w-4xl mx-auto px-4 sm:px-6 pt-6 space-y-6">
        
        {/* Profile Card Header with Avatar */}
        <div className="bg-white rounded-3xl border border-cream-300 p-6 sm:p-8 shadow-card flex flex-col sm:flex-row items-center sm:items-start gap-6">
          <div className="relative">
            {user?.photoURL ? (
              <img
                src={user.photoURL}
                alt={user?.name || 'User Avatar'}
                className="w-24 h-24 rounded-3xl object-cover border-2 border-coral-200 shadow-md"
                referrerPolicy="no-referrer"
              />
            ) : (
              <div className="w-24 h-24 rounded-3xl bg-gradient-to-tr from-coral-500 to-forest-700 flex items-center justify-center text-white font-display font-black text-3xl shadow-md">
                {name ? name.charAt(0).toUpperCase() : 'U'}
              </div>
            )}
            {isGoogleAccount && (
              <span className="absolute -bottom-1 -right-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-white text-charcoal-700 border border-cream-300 shadow-sm flex items-center gap-1">
                <svg className="w-3 h-3" viewBox="0 0 24 24">
                  <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
                  <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
                  <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
                  <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
                </svg>
                Google
              </span>
            )}
          </div>

          <div className="flex-1 text-center sm:text-left space-y-1.5">
            <div className="flex flex-col sm:flex-row sm:items-center gap-2">
              <h2 className="text-2xl font-extrabold text-charcoal-900 font-display">
                {name || 'SignX Communicator'}
              </h2>
              <span className="inline-flex self-center sm:self-auto px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200">
                ACTIVE COMMUNICATOR
              </span>
            </div>
            <p className="text-sm text-charcoal-500 font-mono">
              {email || 'communicator@signx.in'}
            </p>
            <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2 pt-1 text-xs text-charcoal-600">
              <span className="px-2.5 py-1 rounded-xl bg-cream-100 border border-cream-200 font-medium">
                Role: <strong className="text-charcoal-800">{role}</strong>
              </span>
              <span className="px-2.5 py-1 rounded-xl bg-cream-100 border border-cream-200 font-medium">
                Dialect: <strong className="text-charcoal-800">{preferredLanguage}</strong>
              </span>
            </div>
          </div>
        </div>

        {/* Notifications */}
        {saveSuccess && (
          <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-center gap-3">
            <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
            <span>{saveSuccess}</span>
          </div>
        )}

        {saveError && (
          <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-sm flex items-center gap-3">
            <AlertCircle className="w-5 h-5 text-rose-600 shrink-0" />
            <span>{saveError}</span>
          </div>
        )}

        {/* Edit Information Form */}
        <form onSubmit={handleSaveProfile} className="bg-white rounded-3xl border border-cream-300 p-6 sm:p-8 shadow-card space-y-6">
          <div className="border-b border-cream-200 pb-4">
            <h3 className="text-lg font-bold text-charcoal-900 font-display">
              Profile Details & Preferences
            </h3>
            <p className="text-xs text-charcoal-500 mt-0.5">
              Customize your profile details. All updates are automatically synced to your Cloud Firestore database.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
            
            {/* Full Name */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
                <UserIcon className="w-3.5 h-3.5 text-coral-500" /> Full Name
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Enter your full name"
                required
                className="w-full px-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
              />
            </div>

            {/* Email Address */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
                <Mail className="w-3.5 h-3.5 text-coral-500" /> Email Address
              </label>
              <input
                type="email"
                value={email}
                disabled
                className="w-full px-4 py-2.5 rounded-xl border border-cream-200 bg-cream-50 text-charcoal-500 text-sm cursor-not-allowed outline-none"
              />
              <span className="text-[10px] text-charcoal-400">Account identifier cannot be changed</span>
            </div>

            {/* Preferred Indian Language */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
                <Globe className="w-3.5 h-3.5 text-coral-500" /> Preferred Indian Dialect / Language
              </label>
              <select
                value={preferredLanguage}
                onChange={(e) => setPreferredLanguage(e.target.value)}
                className="w-full px-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all bg-white"
              >
                {INDIAN_LANGUAGES.map((lang) => (
                  <option key={lang} value={lang}>{lang}</option>
                ))}
              </select>
            </div>

            {/* Communicator Role */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
                <Award className="w-3.5 h-3.5 text-coral-500" /> Communicator Role / Goal
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full px-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all bg-white"
              >
                {COMMUNICATOR_ROLES.map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </div>

            {/* Phone Number */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
                <Phone className="w-3.5 h-3.5 text-coral-500" /> Phone Number (Optional)
              </label>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 98765 43210"
                className="w-full px-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
              />
            </div>

            {/* Account Status / Security */}
            <div className="space-y-1.5">
              <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
                <Shield className="w-3.5 h-3.5 text-coral-500" /> Authentication Provider
              </label>
              <div className="w-full px-4 py-2.5 rounded-xl border border-cream-200 bg-cream-50 text-charcoal-700 text-sm flex items-center justify-between">
                <span>{isGoogleAccount ? 'Google OAuth2' : 'Firebase Password Auth'}</span>
                <span className="text-[11px] font-bold text-emerald-600 bg-emerald-100 px-2 py-0.5 rounded-md">
                  Verified
                </span>
              </div>
            </div>

          </div>

          {/* Bio / Learning Goal */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-charcoal-700 flex items-center gap-1.5">
              <FileText className="w-3.5 h-3.5 text-coral-500" /> Bio / Learning Goal
            </label>
            <textarea
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              placeholder="Tell us what brings you to SignX, your signing experience, or community interests..."
              rows={3}
              className="w-full px-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all resize-none"
            />
          </div>

          {/* Save Button */}
          <div className="flex items-center justify-end pt-3">
            <button
              type="submit"
              disabled={isSaving}
              className="px-6 py-3 rounded-2xl bg-gradient-to-r from-coral-500 to-coral-600 hover:from-coral-600 hover:to-coral-700 text-white font-bold text-sm shadow-btn transition-all flex items-center gap-2 hover:scale-[1.02] active:scale-[0.98] disabled:opacity-50"
            >
              <Save className="w-4 h-4" />
              <span>{isSaving ? 'Saving to Database...' : 'Save Profile Changes'}</span>
            </button>
          </div>
        </form>

      </main>
    </div>
  );
}
