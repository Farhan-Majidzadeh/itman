import './style.css';
import './ticketing.css';
import './iranian-theme.css';
export const metadata={title:'ITMan Enterprise',description:'سامانه مدیریت فناوری اطلاعات'};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="fa" dir="rtl"><body>{children}</body></html>}

