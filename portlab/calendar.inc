/* Civil arithmetic for canonical successful dates, in the declared input domain. */
static int pve_digits(const char *s, int n)
{
    for (int i=0;i<n;++i) if (s[i]<'0' || s[i]>'9') return 0;
    return 1;
}
static int pve_calendar(struct tm *v)
{
    int y=v->tm_year+1900, m=v->tm_mon, day=v->tm_mday;
    if (y<1900 || y>2399 || m<0 || m>11) return 0;
    int leap=(y%4==0 && (y%100!=0 || y%400==0));
    const int days[]={31,28+leap,31,30,31,30,31,31,30,31,30,31};
    if (day<1 || day>days[m]) return 0;
    int ordinal=day-1;
    for (int i=0;i<m;++i) ordinal+=days[i];
    int prior=y-1;
    int leaps=prior/4-prior/100+prior/400-(1899/4-1899/100+1899/400);
    v->tm_yday=ordinal;
    v->tm_wday=(1+365*(y-1900)+leaps+ordinal)%7;
    return 1;
}
static int pve_canonical(const char *s, size_t n, int kind)
{
    if (kind==0)
        return n==10 && pve_digits(s,4) && s[4]=='-' && pve_digits(s+5,2) &&
               s[7]=='-' && pve_digits(s+8,2);
    if (kind==1)
        return n==8 && pve_digits(s,2) && s[2]=='/' && pve_digits(s+3,2) &&
               s[5]=='/' && pve_digits(s+6,2);
    return (kind==2 ? n==5 : n==8) && pve_digits(s,2) && s[2]==':' &&
           pve_digits(s+3,2) && (kind==2 || (s[5]==':' && pve_digits(s+6,2)));
}
