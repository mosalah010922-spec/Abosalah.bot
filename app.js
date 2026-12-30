document.addEventListener('DOMContentLoaded', () => {
    const list = document.createElement('ul');
    document.body.appendChild(list);

    const companies = [
        { name: 'شركة النور للأدوية', date: '2027-01-10' },
        { name: 'مؤسسة الشفاء فارما', date: '2027-01-15' },
        { name: 'مستودع الأمل للتجارة', date: '2027-01-20' }
    ];

    companies.forEach(company => {
        const li = document.createElement('li');
        li.innerHTML = `<span class="company-name">${company.name}</span> <span class="company-date">${company.date}</span>`;
        list.appendChild(li);
    });
});
