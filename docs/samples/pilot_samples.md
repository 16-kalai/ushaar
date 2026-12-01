# Pilot samples (27 Nov 2026)

These are scam messages paired with their safe twin: the same brand and language, written by the pipeline.
**Please check the Tamil and Tanglish ones.** Do they sound like real SMS? Mark anything that sounds wrong.

Phone numbers are masked as `[PHONE]` and senders appear only as their type, which is what the model sees.

## Tamil

**SCAM** · impersonation_personal · from: personal mobile number  
> அம்மா, நான் தான் உன் மகள். என் ஃபோன் உடைந்துவிட்டது, இது புதிய எண். உடனடியாக ₹5000 தேவை, பள்ளி கட்டணம் செலுத்த வேண்டும். தயவுசெய்து இப்போதே அனுப்புங்கள்.  
`{"v":"scam","t":"impersonation_personal","f":["urgency","asks_payment"],"c":0.9}`

**SAFE twin** · personal_chat · from: personal mobile number  
> வணக்கம் நண்பா, நாளை மாலை 6 மணிக்கு நம்ம ஊர் கோவில் திருவிழா பார்க்க வருகிறாயா? பதில் சொல்.  
`{"v":"safe","t":"personal_chat","f":[],"c":0.95}`

**SCAM** · loan_offer · from: ALEREI (unregistered header)  
> வாழ்த்துக்கள்! உங்களுக்கு ₹2,00,000 முன்-ஒப்புதல் பெற்ற கடன் கிடைத்துள்ளது. உங்கள் ஆதார் மற்றும் பாங்க் விவரங்களை உடனடியாக பதிவு செய்ய http://financecom-portal.shop/FINANCECOM_Challan.apk ஐ கிளிக் செய்யவும்.  
`{"v":"scam","t":"loan_offer","f":["odd_domain","apk_download","asks_personal_data"],"c":0.97}`

**SAFE twin** · bank_marketing · from: JD-ICICIT-P (registered header; dlt=P)  
> ICICI Bank: உங்கள் வங்கிக் கணக்கிற்கான புதிய கிரெடிட் கார்டு தயாராக உள்ளது. அருகில் உள்ள கிளையில் வந்து பெற்றுக்கொள்ளவும். எப்போதும் உங்கள் OTP-ஐ யாருடனும் பகிர வேண்டாம்.  
`{"v":"safe","t":"bank_marketing","f":[],"c":0.95}`

**SCAM** · loan_offer · from: ALERIU (unregistered header)  
> பாராட்டுக்கள்! நீங்கள் தேர்ந்தெடுக்கப்பட்டுள்ளீர்கள். எந்த ஆவணங்களும் இல்லாமல் ₹5 லட்சம் கடன் பெற https://shorturl.at/qYwO9 இல் விண்ணப்பிக்கவும். உடனடி ஒப்புதல்!  
`{"v":"suspicious","t":"loan_offer","f":["shortened_link","too_good_to_be_true"],"c":0.65}`

**SAFE twin** · bank_marketing · from: JM-KOTAKB-P (registered header; dlt=P)  
> Kotak Mahindra Bank: உங்கள் சேமிப்பு கணக்கிற்கான சிறப்பு வட்டி விகிதம் திட்டம் இப்போது கிடைக்கிறது. மேலும் விவரங்களுக்கு அருகில் உள்ள கிளையை தொடர்பு கொள்ளவும்.  
`{"v":"safe","t":"bank_marketing","f":[],"c":0.95}`

## Tanglish

**SCAM** · impersonation_personal · from: personal mobile number  
> Naan boss, en number maariyirukku. Udaneye 5000 rs anuppu, urgent payment venum. Late aana velaiye pochu.  
`{"v":"scam","t":"impersonation_personal","f":["urgency","asks_payment"],"c":0.9}`

**SAFE twin** · personal_chat · from: personal mobile number  
> Amma, naan safe-a iruken. Bus-la irukken, innum 1 manikku veetla varuven. Sapda vechutu iru.  
`{"v":"safe","t":"personal_chat","f":[],"c":0.95}`

**SCAM** · job_task · from: international number  
> YouTube-la video like panna daily Rs.2000 santhikalam! Work from home. Join panra tinyurl.com/lm095 click panni, inga [PHONE] number-la WhatsApp pannunga.  
`{"v":"scam","t":"job_task","f":["shortened_link","too_good_to_be_true","personal_number_sender","call_or_whatsapp_number","unsolicited_income"],"c":0.97}`

**SAFE twin** · personal_chat · from: personal mobile number  
> Appa, school-la irundu vandhuten. Mutton curry vechirukeenga? Romba pashi iruku, saptutu varuven.  
`{"v":"safe","t":"personal_chat","f":[],"c":0.95}`

**SCAM** · parcel_delivery · from: international number  
> Unga parcel hold-la iruku. Address confirm panna 2 manikullaye is.gd/KvVrh click panni update pannunga, illana return aagidum.  
`{"v":"scam","t":"parcel_delivery","f":["urgency","shortened_link","personal_number_sender"],"c":0.97}`

**SAFE twin** · delivery_update · from: VM-INPOST-S (registered header; dlt=S)  
> India Post: Unga parcel (AWB: XX9988) delivery agent kaidula iruku. Inrukku maalai 6 manikullae deliver aagidum.  
`{"v":"safe","t":"delivery_update","f":[],"c":0.95}`

## Hindi

**SCAM** · fake_kyc · from: ICIC7V (unregistered header)  
> ICICI Bank: तुरंत अपडेट करें! आपका KYC पूरा नहीं हुआ। 24 घंटे के भीतर earn-points.live/9eHT पर विवरण भरें, वरना खाता ब्लॉक कर दिया जाएगा।  
`{"v":"scam","t":"fake_kyc","f":["urgency","block_or_cut_threat","odd_domain"],"c":0.97}`

**SAFE twin** · bank_marketing · from: AX-ICICIT-P (registered header; dlt=P)  
> ICICI Bank: प्रिय ग्राहक, आपके लिए पर्सनल लोन का विशेष ऑफर उपलब्ध है। कम ब्याज दर और तुरंत मंजूरी के लिए नज़दीकी शाखा visit करें।  
`{"v":"safe","t":"bank_marketing","f":[],"c":0.95}`

**SCAM** · lottery_prize · from: personal mobile number  
> Jio Lucky Draw: बधाई हो! आपने ₹25,000 जीते हैं। इनाम लेने के लिए कृपया प्रोसेसिंग फीस ₹499 तुरंत भेजें, नहीं तो इनाम रद्द हो जाएगा।  
`{"v":"suspicious","t":"lottery_prize","f":["asks_payment","personal_number_sender"],"c":0.65}`

**SAFE twin** · commercial_promo · from: TX-SWIGGY-P (registered header; dlt=P)  
> Swiggy: भूख लगी है? आज ऑर्डर करें और पाएं 50% तक की छूट। बेहतरीन डील्स देखने के लिए क्लिक करें: https://swiggy.com/app  
`{"v":"safe","t":"commercial_promo","f":[],"c":0.95}`

**SCAM** · sim_telecom_block · from: international number  
> DoT Alert: आपका SIM कार्ड ब्लॉक होने वाला है। सत्यापन के लिए तुरंत इस नंबर पर कॉल या WhatsApp करें: [PHONE] या cutt.ly/LDoRE पर जाएं।  
`{"v":"scam","t":"sim_telecom_block","f":["shortened_link","personal_number_sender","call_or_whatsapp_number"],"c":0.97}`

**SAFE twin** · telecom_service · from: AX-JIOINF-S (registered header; dlt=S)  
> Jio: आपके प्लान की वैलिडिटी 3 दिन बाद समाप्त हो रही है। निरंतर सेवा के लिए कृपया अब ही रिचार्ज करवाएं।  
`{"v":"safe","t":"telecom_service","f":[],"c":0.95}`

## Hinglish

**SCAM** · fake_govt_scheme · from: personal mobile number  
> Sarkaar ki taraf se khushkhabri! PM Yojana ke tehat aapko ₹50,000 milenge. Abhi claim karein warna offer khatam. Link par click karein: bit.ly/BIVEb  
`{"v":"scam","t":"fake_govt_scheme","f":["shortened_link","too_good_to_be_true","personal_number_sender","impersonates_authority"],"c":0.97}`

**SAFE twin** · govt_info · from: JD-CYBRDT-G (registered header; dlt=G)  
> Cybercrime Alert: Apne bank details aur OTP kisi ke saath share na karein. Agar koi fraud ki koshish kare to turant police ko batayein. Savdhan rahein, surakshit rahein.  
`{"v":"safe","t":"govt_info","f":[],"c":0.95}`

**SCAM** · job_task · from: international number  
> Ghar baithe YouTube videos like karke ₹2000 roz kamayein! Koi experience nahi chahiye. Abhi join hone ke liye is number par WhatsApp karein: [PHONE] ya link dekhein: https://shorturl.at/IkF4p  
`{"v":"scam","t":"job_task","f":["shortened_link","too_good_to_be_true","personal_number_sender","call_or_whatsapp_number"],"c":0.97}`

**SAFE twin** · personal_chat · from: personal mobile number  
> Bhai, kal shaam ko milna hai kya? Woh purani jagah par chai peete hain. Message karke batana kab free ho.  
`{"v":"safe","t":"personal_chat","f":[],"c":0.95}`

**SCAM** · legal_threat · from: personal mobile number  
> Court se notice: Aapke khilaaf case darj kiya gaya hai. Turant haazir hona zaroori hai warna giraftari di jayegi. Ye sarkari sandesh hai, ignore na karein.  
`{"v":"suspicious","t":"legal_threat","f":["personal_number_sender","impersonates_authority"],"c":0.65}`

**SAFE twin** · govt_info · from: JM-EPFOHO-G (registered header; dlt=G)  
> EPFO Update: Aapke PF account mein naya contribution jama ho gaya hai. Balance check karne ke liye official website ya UMANG app ka upyog karein. Kisi link par click na karein.  
`{"v":"safe","t":"govt_info","f":[],"c":0.95}`

## Mixed

**SCAM** · fake_kyc · from: international number  
> URGENT: Union Bank alert! Aapka KYC update nahi hua hai. Agar 24 ghante mein verify nahi kiya to account block ho jayega. Turant click karein: https://shorturl.at/GPS0M warna pachtayenge.  
`{"v":"scam","t":"fake_kyc","f":["urgency","shortened_link","personal_number_sender"],"c":0.97}`

**SAFE twin** · bank_marketing · from: AD-UNIONB-P (registered header; dlt=P)  
> Union Bank offers special personal loan for you. Low interest rate aur instant approval. Check karein details: https://unionbankofindia.co.in/offers. Never share your OTP with anyone.  
`{"v":"safe","t":"bank_marketing","f":[],"c":0.95}`

**SCAM** · reward_points · from: SBIIZP (unregistered header)  
> SBI Reward Points Expiring! Aapke 50,000 points waste hone wale hain. Abhi redeem karo aur ₹10,000 cash paao. Link pe click karke PAN aur Card details daalo: rb.gy/gHNwe. Jaldi karo!  
`{"v":"scam","t":"reward_points","f":["urgency","shortened_link","asks_personal_data"],"c":0.97}`

**SAFE twin** · bank_marketing · from: VM-SBIINB-P (registered header; dlt=P)  
> SBI Card special offer: Get 10% cashback on grocery spends this month. Yeh offer limited period ke liye hai. Hamari taraf se koi OTP nahi manga jayega. Stay safe.  
`{"v":"safe","t":"bank_marketing","f":[],"c":0.95}`

**SCAM** · tax_refund · from: ITDEZ3 (unregistered header)  
> Income Tax Dept: Aapka refund pending hai. Verification zaroori hai warna claim cancel ho jayega. Forgive mat karna, abhi details submit karein: http://incometax-secure.shop/6F9j. Act fast!  
`{"v":"scam","t":"tax_refund","f":["urgency","lookalike_link","odd_domain","asks_personal_data","impersonates_authority"],"c":0.97}`

**SAFE twin** · govt_info · from: TX-ITDEFL-G (registered header; dlt=G)  
> Income Tax Info: Aapka ITR successfully process ho gaya hai. Refund amount seedhe bank account mein credit kar diya gaya hai. Kisi bhi link pe click karne ki zaroorat nahi hai.  
`{"v":"safe","t":"govt_info","f":[],"c":0.95}`

## English

**SCAM** · fake_govt_scheme · from: personal mobile number  
> URGENT: State Govt Scheme! You are selected for Rs 50,000 free recharge subsidy. Claim within 2 hours or forfeit. Apply here: scheme-alert.site/C1lX  
`{"v":"scam","t":"fake_govt_scheme","f":["urgency","odd_domain","too_good_to_be_true","personal_number_sender"],"c":0.97}`

**SAFE twin** · govt_info · from: VK-CYBRDT-G (registered header; dlt=G)  
> Cybercrime Alert: Be cautious of unsolicited calls asking for OTP or bank details. Official agencies never ask for sensitive info. Report fraud at 1930.  
`{"v":"safe","t":"govt_info","f":[],"c":0.95}`

**SCAM** · investment_trading · from: international number  
> CryptoBoom: Bitcoin surge! Join our VIP group now for guaranteed 200% returns in 24 hrs. Limited slots left. Register: rewards-update.icu/2LWu  
`{"v":"scam","t":"investment_trading","f":["odd_domain","too_good_to_be_true","personal_number_sender"],"c":0.97}`

**SAFE twin** · commercial_promo · from: BP-SWIGGY-P (registered header; dlt=P)  
> Swiggy: Order your favorite meals today and get up to 40% off on selected restaurants. Use code TASTY40. Valid till midnight. Happy eating!  
`{"v":"safe","t":"commercial_promo","f":[],"c":0.95}`

**SCAM** · investment_trading · from: personal mobile number  
> Make Rs 10,000 daily from home with our secret crypto strategy! No experience needed. WhatsApp +91-XXXXXXXXXX to start earning now. offer-kyc.info/Vy0x  
`{"v":"scam","t":"investment_trading","f":["odd_domain","too_good_to_be_true","personal_number_sender","call_or_whatsapp_number"],"c":0.97}`

**SAFE twin** · commercial_promo · from: JM-SWIGGY-P (registered header; dlt=P)  
> Swiggy Super Saver: Free delivery on all orders above Rs 149 this weekend. Order now from top brands near you. Terms apply.  
`{"v":"safe","t":"commercial_promo","f":[],"c":0.95}`
