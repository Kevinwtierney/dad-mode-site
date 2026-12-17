// Site settings. Edit these, then push. Nothing else needs to change.
window.DADMODE = {
  // Where support emails go. Also shown on the Support, Privacy and Terms pages
  // (those pages have the address written in, so search-and-replace it there too).
  supportEmail: "kevin@tierneydesignsco.com",

  // Waitlist storage, option 1 (used first if set): a Google Sheet via Apps Script.
  // Paste the Web app URL from tools/waitlist-apps-script.gs setup (ends in /exec).
  waitlistScriptUrl: "https://script.google.com/macros/s/AKfycbzd0oA7MB2-wJJKCKTnIWV2x3y7l5h2hiUm9gs_0wVKaBq9LcBP8__EdbLweraREkKH/exec",

  // Waitlist storage, option 2: Supabase (free tier). If neither option is set,
  // the form opens an email to supportEmail instead.
  // See website/README.md for the one-time table setup.
  supabaseUrl: "",      // e.g. "https://abcd1234.supabase.co"
  supabaseAnonKey: ""   // the public "anon" key, safe to publish (row-level security limits it to inserts)
};
