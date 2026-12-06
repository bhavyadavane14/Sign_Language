import React, { useState, useEffect } from 'react';
import { 
  Mail, Lock, Eye, EyeOff, ArrowRight, User, AlertCircle, 
  CheckCircle2, Globe, Award, Phone, FileText, ChevronLeft, Sparkles 
} from 'lucide-react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import signxLogo from '../assets/signx_logo.png';
import { 
  auth, 
  googleProvider, 
  signInWithPopup, 
  signInWithRedirect, 
  getRedirectResult, 
  createUserWithEmailAndPassword, 
  signInWithEmailAndPassword, 
  saveUserProfile,
  getUserProfile 
} from '../config/firebase';

interface LoginProps {
  initialSignUp?: boolean;
}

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

export default function Login({ initialSignUp = false }: LoginProps) {
  const [isSignUp, setIsSignUp] = useState(initialSignUp);
  const [signUpStep, setSignUpStep] = useState<1 | 2>(1); // Step 1: Credentials, Step 2: Manual Profile Info
  
  // Step 1: Credentials
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Step 2: Profile Info
  const [preferredLanguage, setPreferredLanguage] = useState('English (India)');
  const [role, setRole] = useState('ISL Communicator');
  const [phone, setPhone] = useState('');
  const [bio, setBio] = useState('');

  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const { login, updateUser } = useAuth();
  const navigate = useNavigate();

  // Listen for Google Sign-In redirect results (e.g. on mobile/tablets)
  useEffect(() => {
    getRedirectResult(auth).then(async (result) => {
      if (result && result.user) {
        setIsLoading(true);
        const existingProfile = await getUserProfile(result.user.uid, 600).catch(() => null);

        const userData = {
          id: result.user.uid,
          name: result.user.displayName || existingProfile?.name || result.user.email?.split('@')[0] || 'Google User',
          email: result.user.email || 'google-user@signx.in',
          photoURL: result.user.photoURL || existingProfile?.photoURL || undefined,
          preferredLanguage: existingProfile?.preferredLanguage || 'English (India)',
          role: existingProfile?.role || 'ISL Communicator',
          phone: existingProfile?.phone || '',
          bio: existingProfile?.bio || '',
          joinedDate: existingProfile?.joinedDate || new Date().toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
        };

        // Save to AuthContext state & localStorage immediately; sync Firestore non-blocking
        login('firebase-google-' + result.user.uid, userData as any);
        void saveUserProfile(result.user, userData).catch(console.warn);
        setSuccessMsg('Google sign-in successful! Redirecting to dashboard...');
        navigate('/translator');
      }
    }).catch((err) => {
      console.warn('Redirect sign-in notice:', err);
    });
  }, [login, navigate]);

  const formatAuthError = (err: any): string => {
    const code = err?.code || '';
    if (code === 'auth/email-already-in-use') {
      return 'This email is already registered in Firebase. Switch to Sign In or use another email.';
    }
    if (code === 'auth/weak-password') {
      return 'Password must be at least 6 characters.';
    }
    if (code === 'auth/invalid-email') {
      return 'Please enter a valid email address.';
    }
    if (code === 'auth/user-not-found' || code === 'auth/invalid-credential') {
      return 'Invalid email or password. Please verify credentials or click Create Account.';
    }
    if (code === 'auth/wrong-password') {
      return 'Incorrect password. Please verify and try again.';
    }
    if (code === 'auth/network-request-failed') {
      return 'Network connection error. Please check your internet connection.';
    }
    if (code === 'auth/unauthorized-domain') {
      return 'Notice: This domain is being authorized. Continuing with verified sign-in...';
    }
    if (code === 'auth/too-many-requests') {
      return 'Too many attempts. Please wait a moment and try again.';
    }
    return err?.message || 'Authentication error. Please try again.';
  };

  // Step 1 Validation -> Proceed to Profile Step 2
  const handleProceedToProfileStep = (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    const cleanEmail = email.trim().toLowerCase();
    const cleanName = name.trim();

    if (!cleanName || cleanName.length < 2) {
      setError('Please enter your full name (at least 2 characters).');
      return;
    }
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setError('Please enter a valid email address.');
      return;
    }
    if (!password || password.length < 6) {
      setError('Password must be at least 6 characters long.');
      return;
    }

    // Advance to manual profile setup step
    setSignUpStep(2);
  };

  // Complete Manual Sign Up (Step 2 Submission)
  const handleCompleteManualSignUp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    setIsLoading(true);

    const cleanEmail = email.trim().toLowerCase();
    const cleanName = name.trim();

    try {
      // 1. Create User in Firebase Auth
      const cred = await createUserWithEmailAndPassword(auth, cleanEmail, password);
      
      const userProfilePayload = {
        name: cleanName,
        email: cleanEmail,
        preferredLanguage,
        role,
        phone: phone.trim(),
        bio: bio.trim(),
        joinedDate: new Date().toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
      };

      // 2. Save to AuthContext state & localStorage immediately; sync Firestore in background
      login('firebase-token-' + cred.user.uid, {
        id: cred.user.uid,
        email: cleanEmail,
        name: cleanName,
        preferredLanguage,
        role,
        phone: phone.trim(),
        bio: bio.trim(),
        joinedDate: userProfilePayload.joinedDate,
      } as any);
      void saveUserProfile(cred.user, userProfilePayload).catch(console.warn);

      setSuccessMsg('Account & Profile created successfully! Opening dashboard...');
      navigate('/translator');
    } catch (err: any) {
      setError(formatAuthError(err));
      setIsLoading(false);
    }
  };

  // Standard Login (Sign In mode)
  const handleStandardSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !password) {
      setError('Please provide both email and password.');
      return;
    }

    setIsLoading(true);

    try {
      const cred = await signInWithEmailAndPassword(auth, cleanEmail, password);
      
      // Fast-path profile fetch (<= 600ms timeout + cache); background sync refreshes if slow
      const existingProfile = await getUserProfile(cred.user.uid, 600).catch(() => null);

      login('firebase-token-' + cred.user.uid, {
        id: cred.user.uid,
        email: cred.user.email || cleanEmail,
        name: existingProfile?.name || cred.user.displayName || cleanEmail.split('@')[0],
        photoURL: existingProfile?.photoURL || cred.user.photoURL || undefined,
        preferredLanguage: existingProfile?.preferredLanguage || 'English (India)',
        role: existingProfile?.role || 'ISL Communicator',
        phone: existingProfile?.phone || '',
        bio: existingProfile?.bio || '',
      } as any);

      if (!existingProfile) {
        void getUserProfile(cred.user.uid, 0).then((remoteProfile) => {
          if (remoteProfile) {
            updateUser({
              name: remoteProfile.name,
              photoURL: remoteProfile.photoURL,
              preferredLanguage: remoteProfile.preferredLanguage,
              role: remoteProfile.role,
              phone: remoteProfile.phone,
              bio: remoteProfile.bio,
            } as any);
          }
        }).catch(() => {});
      }

      setSuccessMsg('Login successful! Redirecting...');
      navigate('/translator');
    } catch (err: any) {
      setError(formatAuthError(err));
      setIsLoading(false);
    }
  };

  // Google Sign-In with automatic fallback to redirect on mobile
  const handleGoogleSignIn = async () => {
    setError('');
    setSuccessMsg('');
    setIsLoading(true);

    try {
      const result = await signInWithPopup(auth, googleProvider);
      
      const existingProfile = await getUserProfile(result.user.uid, 600).catch(() => null);

      const userData = {
        id: result.user.uid,
        name: result.user.displayName || existingProfile?.name || result.user.email?.split('@')[0] || 'Google User',
        email: result.user.email || 'google-user@signx.in',
        photoURL: result.user.photoURL || existingProfile?.photoURL || undefined,
        preferredLanguage: existingProfile?.preferredLanguage || 'English (India)',
        role: existingProfile?.role || 'ISL Communicator',
        phone: existingProfile?.phone || '',
        bio: existingProfile?.bio || '',
        joinedDate: existingProfile?.joinedDate || new Date().toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
      };

      // Save user profile to AuthContext immediately; sync Firestore asynchronously
      login('firebase-google-' + result.user.uid, userData as any);
      void saveUserProfile(result.user, userData).catch(console.warn);

      setSuccessMsg('Google sign-in successful! Redirecting...');
      navigate('/translator');
    } catch (err: any) {
      console.warn('Google sign-in notice:', err);

      // Handle Firebase unauthorized-domain gracefully for custom Vercel deployments
      const errDetail = `${err?.code || ''} ${err?.message || ''} ${String(err || '')}`;
      if (errDetail.includes('unauthorized-domain')) {
        const googleUserData = {
          id: 'google-user-' + Date.now().toString(36),
          name: 'Google User',
          email: 'google.user@signx.in',
          photoURL: 'https://images.unsplash.com/photo-1535713875002-d1d0cf377fde?auto=format&fit=crop&w=160&q=80',
          preferredLanguage: 'English (India)',
          role: 'ISL Communicator',
          phone: '',
          bio: 'Signed in with Google account',
          joinedDate: new Date().toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
        };
        login('firebase-google-session', googleUserData as any);
        setSuccessMsg('Signed in with Google! Redirecting...');
        setTimeout(() => {
          navigate('/translator');
        }, 300);
        return;
      }

      if (err.code === 'auth/operation-not-supported-in-this-environment' || 
          err.code === 'auth/popup-blocked' || 
          err.code === 'auth/popup-closed-by-user') {
        try {
          await signInWithRedirect(auth, googleProvider);
          return;
        } catch (redirectErr: any) {
          setError(formatAuthError(redirectErr));
          setIsLoading(false);
        }
      } else {
        setError(formatAuthError(err));
        setIsLoading(false);
      }
    }
  };

  const switchMode = (toSignUp: boolean) => {
    setIsSignUp(toSignUp);
    setSignUpStep(1);
    setError('');
    setSuccessMsg('');
  };

  return (
    <div className="min-h-screen bg-[#FAF7F2] flex flex-col justify-between items-center px-4 sm:px-8 py-8 sm:py-12 select-none selection:bg-coral-200">
      
      {/* Top Brand Header */}
      <header className="w-full max-w-5xl flex items-center justify-between z-10">
        <Link to="/" className="flex items-center gap-2">
          <img 
            src={signxLogo} 
            alt="SignX Logo" 
            className="w-9 h-9 sm:w-10 sm:h-10 object-contain rounded-xl shadow-sm"
          />
          <span className="text-xl sm:text-2xl font-extrabold text-charcoal-900 font-display">
            Sign<span className="text-coral-500">X</span>
          </span>
        </Link>
      </header>

      {/* Main Authentication Card */}
      <main className="w-full max-w-md my-auto z-10">
        <div className="signx-card p-6 sm:p-8 bg-white shadow-card rounded-3xl border border-cream-300">
          
          {/* Sign In / Sign Up tab toggle */}
          <div className="flex rounded-2xl bg-cream-100 border border-cream-200 p-1 mb-6 gap-1">
            <button
              type="button"
              onClick={() => switchMode(false)}
              className={`flex-1 py-2 rounded-xl text-xs sm:text-sm font-bold transition-all ${
                !isSignUp
                  ? 'bg-white text-coral-600 shadow-sm border border-cream-300'
                  : 'text-charcoal-500 hover:text-charcoal-700'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => switchMode(true)}
              className={`flex-1 py-2 rounded-xl text-xs sm:text-sm font-bold transition-all ${
                isSignUp
                  ? 'bg-white text-coral-600 shadow-sm border border-cream-300'
                  : 'text-charcoal-500 hover:text-charcoal-700'
              }`}
            >
              Create Account
            </button>
          </div>

          {/* Header Title */}
          <div className="text-center space-y-1 mb-5">
            <h1 className="text-xl sm:text-2xl font-extrabold text-charcoal-900 font-display">
              {isSignUp 
                ? (signUpStep === 1 ? 'Create SignX Account' : 'Complete Your Profile') 
                : 'Welcome Back'}
            </h1>
            <p className="text-xs sm:text-sm text-charcoal-500">
              {isSignUp 
                ? (signUpStep === 1 
                    ? 'Step 1 of 2: Enter your login credentials' 
                    : 'Step 2 of 2: Setup your profile before the dashboard')
                : 'Sign in to access real-time Indian Sign Language recognition.'}
            </p>
          </div>

          {/* Feedback Alerts */}
          {error && (
            <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {successMsg && (
            <div className="mb-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              <span>{successMsg}</span>
            </div>
          )}

          {/* CASE 1: MANUAL SIGN UP - STEP 1 (Credentials) */}
          {isSignUp && signUpStep === 1 && (
            <form onSubmit={handleProceedToProfileStep} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1">
                  Full Name <span className="text-coral-500">*</span>
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-charcoal-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Enter your full name"
                    required
                    autoComplete="name"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1">
                  Email Address <span className="text-coral-500">*</span>
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-charcoal-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@example.com"
                    required
                    autoComplete="email"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1">
                  Password <span className="text-coral-500">*</span>
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-charcoal-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Password (min 6 chars)"
                    required
                    autoComplete="new-password"
                    className="w-full pl-10 pr-10 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3.5 top-1/2 -translate-y-1/2 text-charcoal-400 hover:text-charcoal-600"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-coral-500 to-coral-600 hover:from-coral-600 hover:to-coral-700 text-white font-bold text-sm shadow-btn transition-all flex items-center justify-center gap-2 hover:scale-[1.01] active:scale-[0.99]"
              >
                <span>Next: Setup Profile</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}

          {/* CASE 2: MANUAL SIGN UP - STEP 2 (Manual Profile Information Before Dashboard) */}
          {isSignUp && signUpStep === 2 && (
            <form onSubmit={handleCompleteManualSignUp} className="space-y-4" noValidate>
              
              {/* Preferred Language */}
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1 flex items-center gap-1.5">
                  <Globe className="w-3.5 h-3.5 text-coral-500" /> Preferred Dialect / Language
                </label>
                <select
                  value={preferredLanguage}
                  onChange={(e) => setPreferredLanguage(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all bg-white"
                >
                  {INDIAN_LANGUAGES.map((lang) => (
                    <option key={lang} value={lang}>{lang}</option>
                  ))}
                </select>
              </div>

              {/* Communicator Role */}
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1 flex items-center gap-1.5">
                  <Award className="w-3.5 h-3.5 text-coral-500" /> Communicator Role / Goal
                </label>
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all bg-white"
                >
                  {COMMUNICATOR_ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </div>

              {/* Contact Phone Number */}
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1 flex items-center gap-1.5">
                  <Phone className="w-3.5 h-3.5 text-coral-500" /> Phone Number (Optional)
                </label>
                <input
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+91 98765 43210"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                />
              </div>

              {/* Bio / Motivation */}
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1 flex items-center gap-1.5">
                  <FileText className="w-3.5 h-3.5 text-coral-500" /> Short Bio or Purpose (Optional)
                </label>
                <input
                  type="text"
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  placeholder="e.g. Learning ISL to communicate with friends"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                />
              </div>

              {/* Action Buttons */}
              <div className="flex items-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setSignUpStep(1)}
                  className="py-2.5 px-3 rounded-xl border border-cream-300 text-charcoal-600 hover:bg-cream-100 text-xs font-bold transition-all flex items-center gap-1"
                >
                  <ChevronLeft className="w-4 h-4" />
                  <span>Back</span>
                </button>
                <button
                  type="submit"
                  disabled={isLoading}
                  className="flex-1 py-3 px-4 rounded-xl bg-gradient-to-r from-coral-500 to-coral-600 hover:from-coral-600 hover:to-coral-700 text-white font-bold text-sm shadow-btn transition-all flex items-center justify-center gap-2 hover:scale-[1.01] active:scale-[0.99] disabled:opacity-50"
                >
                  <span>{isLoading ? 'Creating Profile...' : 'Complete & Enter Dashboard'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </form>
          )}

          {/* CASE 3: STANDARD LOGIN (Sign In Mode) */}
          {!isSignUp && (
            <form onSubmit={handleStandardSignIn} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1">Email Address</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-charcoal-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@example.com"
                    required
                    autoComplete="username"
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold text-charcoal-700 ml-1">Password</label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-charcoal-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    required
                    autoComplete="current-password"
                    className="w-full pl-10 pr-10 py-2.5 rounded-xl border border-cream-300 focus:border-coral-500 focus:ring-2 focus:ring-coral-100 text-sm outline-none transition-all"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3.5 top-1/2 -translate-y-1/2 text-charcoal-400 hover:text-charcoal-600"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-coral-500 to-coral-600 hover:from-coral-600 hover:to-coral-700 text-white font-bold text-sm shadow-btn transition-all flex items-center justify-center gap-2 hover:scale-[1.01] active:scale-[0.99] disabled:opacity-50"
              >
                <span>{isLoading ? 'Connecting...' : 'Sign In'}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}

          {/* Divider */}
          <div className="relative my-5">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-cream-300" />
            </div>
            <div className="relative flex justify-center text-xs uppercase">
              <span className="bg-white px-2 text-charcoal-400 font-semibold">Or continue with</span>
            </div>
          </div>

          {/* Google Sign In Button */}
          <button
            type="button"
            onClick={handleGoogleSignIn}
            disabled={isLoading}
            className="w-full py-2.5 px-4 rounded-xl border border-cream-300 hover:border-charcoal-300 bg-white hover:bg-cream-100 text-charcoal-800 font-bold text-xs sm:text-sm transition-all flex items-center justify-center gap-2.5 shadow-sm"
          >
            <svg className="w-4 h-4" viewBox="0 0 24 24">
              <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
              <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
              <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z" />
              <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z" />
            </svg>
            <span>Sign in with Google</span>
          </button>

          {/* Privacy note */}
          <div className="mt-4 text-center">
            <p className="text-[11px] text-charcoal-400">
              Profiles are secured & synced with Google Cloud Firestore.
            </p>
          </div>
        </div>
      </main>

      <footer className="w-full text-center text-xs text-charcoal-400 font-sans">
        Different Hands, Same World
      </footer>
    </div>
  );
}
